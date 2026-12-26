"""Grok (grok.com) qua một cửa sổ Edge/Chrome THẬT, cùng cách làm với `meta_web.py`.

Mục đích: Grok là nơi CHÍNH đọc chữ in trên hình (cho phép đính tới 100 ảnh một tin), DeepSeek là nơi phụ (xem `doc_chu._read_batches`). Bước này CHỈ có phần nền: đăng nhập và kiểm tra phiên.

ĐĂNG NHẬP BẰNG COOKIE (người dùng yêu cầu 12/11/2026): grok.com đặt màn "Thực hiện xác minh bảo mật" của Cloudflare ("Xác minh bạn là con người") ngay khi mở bằng trình duyệt có cổng
gỡ lỗi nên không đăng nhập và không đi qua được bằng cách tự động. Cách đi: người dùng xuất cookie của grok.com từ CHÍNH trình duyệt đã đăng nhập (tiện ích như Cookie-Editor, định dạng JSON
hoặc Netscape cookies.txt, nhớ có `cf_clearance` và `sso`), dán vào trang AI dịch; `import_cookies` lọc chỉ giữ cookie của grok.com / x.ai / x.com, lưu riêng tư (`data/grok_cookies.json`, quyền
600) và `_page()` nạp chúng vào trình duyệt bằng DevTools (`Network.setCookie`) TRƯỚC khi mở trang. `cf_clearance` gắn với User-Agent và địa chỉ mạng của máy đã lấy nó, nên phải xuất từ cùng máy,
cùng trình duyệt (Edge) và cùng mạng. Cách dự phòng: `login_start` mở một cửa sổ thường (không có cổng gỡ lỗi nên Cloudflare không chặn) để tự vượt xác minh và đăng nhập, rồi đóng cửa sổ.

GIÁ TRỊ COOKIE KHÔNG BAO GIỜ ra khỏi máy này: không trả về qua API (chỉ số lượng, tên miền, hạn dùng sớm nhất, có/không `cf_clearance`), không ghi log, không nằm trong thong báo lỗi
(kể cả lỗi kiểm tra dữ liệu: route không đặt giới hạn độ dài trên trường dán cookie vì pydantic lặp lại nội dung đã nhập trong lỗi). Nên dùng TÀI KHOẢN PHỤ. Không giả User-Agent."""

import json
import os
import re
import secrets
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.ai.services import chat_web, cho_xac_minh
from backend.shared.trinh_duyet import trinh_duyet_chung
from backend.database.luu_tru import doc_json, ghi_json, ghi_rieng_tu
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "Grok"
URL = "https://grok.com/"
CONFIG_FILE = THU_MUC_DU_LIEU / "grokweb.json"
COOKIE_FILE = THU_MUC_DU_LIEU / "grok_cookies.json"
PROFILE = chat_web.PROFILE_ROOT / "grok-web"
INPUT_SELECTOR = os.environ.get("GROK_INPUT_SELECTOR") or 'textarea, [contenteditable="true"], [role="textbox"]'
MIEN_CHO_PHEP = ("grok.com", "x.ai", "x.com")            # chỉ giữ cookie của các miền này (các miền khác trong tệp xuất bị bỏ, không lưu)
TOI_DA_COOKIE = 200
TOI_DA_GIA_TRI = 8192                                     # byte của một cookie

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
CLOUDFLARE_CHO = 30                                       # giây chờ màn xác minh Cloudflare tự qua trước khi báo lỗi
MSG_CLOUDFLARE = cho_xac_minh.thong_bao("grok.com", LABEL,      # nút mặc định "Đăng nhập lại Grok" = đúng chữ trên thẻ ở Quản lý AI › AI web chat
                                        them="Cách khác: nhập lại cookie gồm cf_clearance và sso lấy từ CHÍNH trình duyệt và mạng này.")
QUEUE_TIMEOUT = 900
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_xac_minh = cho_xac_minh.ChoXacMinh("grok")        # đang chờ người dùng qua màn xác minh Cloudflare (xem cho_xac_minh)
_session: dict | None = None
_reaper_started = False


class GrokWebError(RuntimeError):
    """Lỗi dùng Grok web; thong báo là tiếng Việt, không chứa dữ liệu đăng nhập."""
    het_luot = False                       # True ở `GrokHetLuot`: nơi gọi (đọc chữ, nghe âm thanh) không thử lại Grok mà chuyển ngay sang nơi khác (Qwen, DeepSeek...)


class GrokHetLuot(GrokWebError):
    """Grok báo hết lượt / đạt giới hạn gói miễn phí. Người dùng (13/11/2026): "nếu Grok đến giới hạn thì chuyển sang Qwen và thông báo"."""
    het_luot = True


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Grok web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    for k in [k for k, v in cfg.items() if v is None]:
        cfg.pop(k)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Grok web")


def da_dang_nhap() -> bool:
    """Đã kiểm tra thấy phiên đăng nhập Grok ở máy này (chỉ đọc cấu hình, không mở trình duyệt); phiên có thể đã hết hạn thật, khi đó lần dùng sau báo lỗi rõ ràng."""
    return bool(_read_config().get("logged_in_at"))


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# Hết lượt thì NGHỈ Grok một lúc (lưu ở cấu hình nên khởi động lại server vẫn nhớ): các video sau đi thẳng sang Qwen, khỏi tải âm thanh lên Grok rồi mới biết là hết lượt. Một lượt hỏi
# thành công (`_xoa_het_luot`) hoặc bấm "Thử lại Grok" (`bo_het_luot`) thì dùng Grok lại ngay.
NGHI_SAU_HET_LUOT = int(os.environ.get("GROK_NGHI_HET_LUOT") or 30 * 60)


def _het_luot() -> GrokHetLuot:
    """Ghi nhận Grok vừa báo hết lượt (bắt đầu nghỉ) và trả lỗi để ném lên."""
    try:
        _update_config(het_luot_den=time.time() + NGHI_SAU_HET_LUOT, het_luot_luc=time.strftime("%Y-%m-%dT%H:%M:%S"))
    except Exception:
        pass                                                                  # không ghi được cấu hình thì vẫn báo lỗi hết lượt như thường
    return GrokHetLuot(f"{LABEL} báo hết lượt hoặc giới hạn sử dụng.")


def con_lai_het_luot() -> int:
    """Số giây Grok còn đang nghỉ vì hết lượt (0 = dùng được)."""
    try:
        return max(0, int(float(_read_config().get("het_luot_den") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def dang_het_luot() -> bool:
    return con_lai_het_luot() > 0


def _xoa_het_luot() -> None:
    if _read_config().get("het_luot_den"):
        _update_config(het_luot_den=None, het_luot_luc=None)


def bo_het_luot() -> dict:
    """Người dùng muốn thử lại Grok ngay (ví dụ vừa nâng cấp gói): bỏ thời gian nghỉ."""
    _xoa_het_luot()
    return status()


# ---------------------------------------------------------------- cookie

def _mien(domain: str) -> str:
    return str(domain or "").strip().lstrip(".").lower()


def _mien_hop_le(domain: str) -> bool:
    d = _mien(domain)
    return any(d == m or d.endswith("." + m) for m in MIEN_CHO_PHEP)


def _so(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _chuan_hoa(raw: dict) -> dict | None:
    """Một cookie ở dạng chuẩn {name, value, domain, path, secure, httpOnly, expires, sameSite, hostOnly} hoặc None nếu sai/không đủ."""
    name, value = raw.get("name"), raw.get("value")
    if not isinstance(name, str) or not isinstance(value, str) or not name or any(c in name for c in " \t\r\n;=,"):
        return None
    if len(value.encode("utf-8")) > TOI_DA_GIA_TRI or any(c in value for c in "\r\n\x00"):
        return None
    domain = str(raw.get("domain") or "").strip()
    if not domain:
        return None
    same = str(raw.get("sameSite") or "").lower()
    same = {"no_restriction": "None", "none": "None", "lax": "Lax", "strict": "Strict"}.get(same)
    return {"name": name, "value": value, "domain": domain, "path": str(raw.get("path") or "/") or "/", "secure": bool(raw.get("secure")),
            "httpOnly": bool(raw.get("httpOnly")), "expires": _so(raw.get("expires", raw.get("expirationDate"))), "sameSite": same,
            "hostOnly": bool(raw.get("hostOnly"))}


def _doc_netscape(text: str) -> list:
    out = []
    for dong in text.splitlines():
        dong = dong.strip()
        http_only = dong.startswith("#HttpOnly_")
        if http_only:
            dong = dong[len("#HttpOnly_"):]
        if not dong or dong.startswith("#"):
            continue
        cot = dong.split("\t")
        if len(cot) < 7:
            continue
        out.append({"domain": cot[0], "path": cot[2], "secure": cot[3].upper() == "TRUE", "expires": cot[4], "name": cot[5], "value": "\t".join(cot[6:]),
                    "httpOnly": http_only, "hostOnly": not cot[0].startswith(".")})
    return out


def parse_cookies(text: str) -> tuple:
    """(các cookie hợp lệ của grok.com / x.ai / x.com, số cookie đã bỏ) từ nội dung dán vào: JSON (danh sách, hoặc {"cookies": [...]}) hoặc Netscape cookies.txt. Lỗi là
    GrokWebError với thong báo KHÔNG chứa nội dung đã dán."""
    text = (text or "").strip()
    if not text:
        raise GrokWebError("Chưa dán cookie.")
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except ValueError:
            raise GrokWebError("Cookie dạng JSON bị hỏng (không đọc được). Xuất lại từ tiện ích rồi dán nguyên văn.") from None
        if isinstance(data, dict):
            data = data.get("cookies")
        if not isinstance(data, list):
            raise GrokWebError("Cookie dạng JSON phải là một danh sách (Cookie-Editor: Export > JSON).")
        tho = [c for c in data if isinstance(c, dict)]
    else:
        tho = _doc_netscape(text)
    if not tho:
        raise GrokWebError("Không đọc được cookie nào: dán JSON (Cookie-Editor: Export > JSON) hoặc Netscape cookies.txt.")
    hop_le, bo = [], 0
    for c in tho:
        chuan = _chuan_hoa(c) if _mien_hop_le(c.get("domain")) else None
        if chuan is None:
            bo += 1
        else:
            hop_le.append(chuan)
    if not hop_le:
        raise GrokWebError("Không có cookie nào của grok.com (hoặc x.ai, x.com) trong nội dung đã dán. Hãy xuất cookie khi đang mở trang grok.com.")
    if len(hop_le) > TOI_DA_COOKIE:
        raise GrokWebError(f"Quá nhiều cookie ({len(hop_le)}, tối đa {TOI_DA_COOKIE}).")
    return hop_le, bo


def _doc_cookie() -> list:
    """Các cookie đã lưu (rỗng nếu chưa có hoặc file hỏng). Chỉ dùng trong module này và không bao giờ trả ra ngoài."""
    try:
        data = json.loads(COOKIE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [c for c in data if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("value"), str)] if isinstance(data, list) else []


def _tom_tat_cookie(cookies: list) -> dict:
    """Thông tin AN TOÀN về bộ cookie (không có tên từng cookie ngoài hai dấu hiệu cần biết, không có giá trị)."""
    han = [c["expires"] for c in cookies if c.get("expires")]
    return {"count": len(cookies), "domains": sorted({_mien(c.get("domain")) for c in cookies}),
            "has_clearance": any(c.get("name") == "cf_clearance" for c in cookies), "has_session": any(c.get("name") in ("sso", "sso-rw") for c in cookies),
            "earliest_expiry": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(min(han))) if han else ""}


def import_cookies(text: str) -> dict:
    """Lưu cookie đăng nhập dán vào (thay bộ cũ). Trả thong tin an toàn: {count, dropped, domains, has_clearance, has_session, earliest_expiry}. Chưa tính là "đã đăng nhập":
    chỉ khi `check()` thấy trang vào được mới ghi `logged_in_at`."""
    cookies, bo = parse_cookies(text)
    COOKIE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tam = COOKIE_FILE.with_name(COOKIE_FILE.name + ".tmp")
    ghi_rieng_tu(tam, json.dumps(cookies, ensure_ascii=False))
    os.replace(tam, COOKIE_FILE)
    _update_config(cookies_at=time.strftime("%Y-%m-%dT%H:%M:%S"), logged_in_at=None)      # cookie mới thì phải kiểm tra lại
    _xac_minh.thu_lai()                                                                    # cf_clearance mới có thể đã gỡ xác minh: lượt kế tiếp mở trang thật
    if _browser_lock.acquire(blocking=False):                                              # cửa sổ đang giữ đã nạp bộ cũ: đóng để lần sau nạp bộ mới
        try:
            _close_session()
        finally:
            _browser_lock.release()
    return {**_tom_tat_cookie(cookies), "dropped": bo}


def delete_cookies() -> dict:
    """Xoá bản cookie đã lưu. Cookie đã nạp vào hồ sơ trình duyệt chung thì giữ nguyên (không xoá cookie của cả hồ sơ: sẽ làm mất phiên đăng nhập của các tính năng khác)."""
    try:
        COOKIE_FILE.unlink()
    except OSError:
        pass
    _update_config(cookies_at=None, logged_in_at=None)
    return status()


def _tham_so_cookie(c: dict) -> dict:
    """Tham số `Network.setCookie`. Cookie `__Host-` không được có Domain nên đặt bằng `url`; cookie phiên (không hạn) thì bỏ `expires`."""
    p = {"name": c["name"], "value": c["value"], "path": c.get("path") or "/", "secure": bool(c.get("secure")), "httpOnly": bool(c.get("httpOnly"))}
    if c["name"].startswith("__Host-"):
        p.update(url=f"https://{_mien(c.get('domain'))}/", secure=True, path="/")
    else:
        p["domain"] = _mien(c.get("domain")) if c.get("hostOnly") else "." + _mien(c.get("domain"))
    if c.get("expires"):
        p["expires"] = float(c["expires"])
    if c.get("sameSite"):
        p["sameSite"] = c["sameSite"]
    return p


def _nap_cookie(cdp, sid) -> int:
    """Nạp các cookie đã lưu vào trình duyệt; trả số cookie nạp được. Cookie đã hết hạn thì bỏ qua. Lỗi từng cookie chỉ bỏ qua (không ghi giá trị ở đâu cả)."""
    cookies = _doc_cookie()
    if not cookies:
        return 0
    cdp.call("Network.enable", session=sid)
    bay_gio, ok = time.time(), 0
    for c in cookies:
        if c.get("expires") and c["expires"] < bay_gio:
            continue
        try:
            r = cdp.call("Network.setCookie", _tham_so_cookie(c), session=sid)
            ok += 1 if (r or {}).get("success", True) else 0
        except Exception:
            pass
    return ok


def status() -> dict:
    cfg = _read_config()
    cookies = _doc_cookie()
    with _login_lock:
        login = {"state": _login["state"], "message": _login["message"]}
    return {
        "label": LABEL,
        "logged_in_at": str(cfg.get("logged_in_at") or ""),
        "cookies_at": str(cfg.get("cookies_at") or ""),
        "cookies": _tom_tat_cookie(cookies) if cookies else None,
        "browser": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None,
        "login": login,
        "last": dict(_last),
        "xac_minh": _xac_minh.can_xac_minh(),                     # lần mở trang gần nhất gặp màn xác minh Cloudflare, chưa qua
        "phien_cu": bool(get_last_session_url()),                  # đã nhớ một cuộc trò chuyện để dùng lại (không trả link ra ngoài)
        "het_luot_con": con_lai_het_luot(),                        # giây còn nghỉ vì Grok hết lượt (0 = dùng được); các nguồn dùng AI chuyển sang Qwen trong lúc này
        "het_luot_luc": str(cfg.get("het_luot_luc") or ""),
    }


# ---------------------------------------------------------------- điều khiển trang

# Trạng thái trang: có ô nhập không, trang còn mời đăng nhập không, có đang ở màn xác minh Cloudflare không, các ô chọn file.
_STATE_SCRIPT = """(() => {
  const text = ((document.body && document.body.innerText) || '').slice(0, 4000);
  const btn = [...document.querySelectorAll('button, [role=button], a')].map((b) => (b.getAttribute('aria-label') || b.innerText || '').trim());
  const editors = [...document.querySelectorAll(__INPUT__)].filter((e) => e.offsetParent !== null);
  const title = document.title || '';
  return JSON.stringify({
    host: location.hostname, path: location.pathname, title: title,
    input: editors.length > 0,
    cloudflare: /just a moment|chờ một chút|attention required|security verification|xác minh bảo mật/i.test(title + ' ' + text.slice(0, 400)),
    login_cta: btn.some((t) => /^(đăng nhập|sign in|log in|login|đăng ký|sign up)$/i.test(t)),
    files: [...document.querySelectorAll('input[type=file]')].map((i) => ({multiple: i.multiple})),
  });
})()"""


def _js(template: str) -> str:
    return template.replace("__INPUT__", json.dumps(INPUT_SELECTOR))


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def signed_in(st: dict) -> bool:
    """Đã đăng nhập: có ô nhập, không còn mời đăng nhập và không ở màn xác minh."""
    return bool(st.get("input")) and not st.get("login_cta") and not st.get("cloudflare")


def _close_session() -> None:
    """Đóng cửa sổ đang giữ (nếu có). Gọi khi đang giữ _browser_lock, hoặc lúc thoát tiến trình."""
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc đã nạp cookie; mở cửa sổ ngoài màn hình nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not chat_web._alive(_session)):
        _close_session()
    if _session is None:
        proc, cdp = chat_web._launch(size="1280,900", offscreen=True, profile=PROFILE)
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
            _nap_cookie(cdp, sid)
        except Exception:
            chat_web._shutdown(proc, cdp)
            raise
        _session = {"proc": proc, "cdp": cdp, "sid": sid, "used": time.time()}
        if not _reaper_started:
            import atexit
            _reaper_started = True
            atexit.register(_close_session)
            threading.Thread(target=_reap_idle, daemon=True).start()
    return _session["cdp"], _session["sid"]


def _reap_idle() -> None:
    """Luồng nền: đóng cửa sổ khi rảnh quá IDLE_CLOSE giây, không chen vào lúc đang dùng (xem canh_phien_ranh)."""
    canh_phien_ranh(lambda: _session, lambda: IDLE_CLOSE, lambda: _browser_lock, lambda: _close_session())


def _open(cdp, sid, url: str = URL, that: bool = False) -> dict:
    """Mở grok.com và chờ ô nhập. Màn xác minh Cloudflare được chờ tới CLOUDFLARE_CHO giây (đôi khi tự qua nhờ cookie `cf_clearance`) rồi mới báo lỗi.
    Vừa gặp xác minh mà chưa ai qua thì báo lỗi ngay, không mở trang (xem cho_xac_minh); `that` (kiểm tra, đăng nhập) luôn mở trang thật."""
    if not that and _xac_minh.dang_cho():
        raise GrokWebError(MSG_CLOUDFLARE)
    cdp.call("Page.navigate", {"url": url}, session=sid, timeout=PAGE_TIMEOUT)
    t0 = time.time()
    st: dict = {}
    while time.time() - t0 < READY_TIMEOUT:
        st = _state(cdp, sid)
        if st.get("cloudflare"):
            if time.time() - t0 > CLOUDFLARE_CHO:
                _xac_minh.gap()
                raise GrokWebError(MSG_CLOUDFLARE)
        elif signed_in(st):
            _xac_minh.xong()
            return st
        elif st.get("login_cta") and st.get("input") is not None and time.time() - t0 > 8:
            break                                   # trang đã dựng xong mà vẫn mời đăng nhập
        time.sleep(0.5)
    if st.get("login_cta"):
        raise GrokWebError(f"Chưa đăng nhập {LABEL}: cookie đã hết hạn, thiếu cookie sso, hoặc chưa nhập. Hãy xuất lại cookie khi đang đăng nhập grok.com rồi dán vào đây.")
    raise GrokWebError(f"Không thấy ô nhập của {LABEL}: giao diện trang có thể đã đổi (chỉnh GROK_INPUT_SELECTOR) hoặc cookie chưa đủ để đăng nhập.")


# ---------------------------------------------------------------- TÁI DÙNG cuộc trò chuyện (như DeepSeek/ChatGPT)
# Người dùng (13/11/2026): "lưu ý không tạo session chat mỗi lần, cần dùng lại đoạn chat cũ như các web chat AI khác (tránh bị quét spam)". Mỗi lần mở trang gốc grok.com là một cuộc trò chuyện MỚI
# (từng để lại một cuộc cho mỗi lần đọc chữ/nghe âm thanh), nên nay MỌI lượt hỏi dùng lại cuộc ở `last_session_url` (grokweb.json) và chỉ mở cuộc mới khi cuộc đó không dùng tiếp được (đã bị
# xoá, trang báo quá dài/đầy cửa sổ ngữ cảnh, hoặc cuộc cũ không trả lời đúng định dạng). Vì trang cuộc cũ còn cả lịch sử: (1) mỗi tin gắn mã `(ref-xxxx)` và chỉ đọc phần chữ SAU mã đó,
# không nhầm với dòng DONE/dòng lời của lần hỏi trước; (2) số file đính kèm đo theo mức nền trước khi đính, không đếm file của tin cũ; (3) chờ lịch sử tải xong mới gõ.
CUOC_RE = re.compile(r"^https://grok\.com/(?:c|chat)/[0-9A-Za-z_-]+(?:[/?#].*)?$")
LICH_SU_YEN = 2.0              # giây độ dài chữ của trang đứng yên thì coi lịch sử đã tải xong
LICH_SU_TOI_DA = 20.0
_CUOC_KHONG_DUNG = re.compile(r"conversation (is )?(too long|full)|context (window|length|limit)|quá dài|cửa sổ ngữ cảnh|start a new (chat|conversation)|bắt đầu (cuộc )?(trò chuyện|chat) mới", re.I)


class GrokCuocKhongDung(GrokWebError):
    """Cuộc trò chuyện cũ không dùng tiếp được (đầy, quá dài, không trả lời đúng định dạng): người gọi bỏ nó và hỏi lại ĐÚNG MỘT lần trong cuộc mới."""


def get_last_session_url() -> str:
    u = str(_read_config().get("last_session_url") or "")
    return u if CUOC_RE.match(u) else ""


def set_last_session_url(url: str) -> None:
    if CUOC_RE.match(url or ""):
        _update_config(last_session_url=url)


def clear_last_session_url() -> None:
    _update_config(last_session_url=None)


def _cho_lich_su(cdp, sid) -> None:
    """Cuộc cũ: ô nhập hiện trước khi lịch sử tải xong và trang còn dựng lại; gõ lúc đó thì chữ mất. Đợi độ dài chữ của trang đứng yên `LICH_SU_YEN` giây (tối đa `LICH_SU_TOI_DA`)."""
    t0, dai, doi = time.time(), -1, time.time()
    while time.time() - t0 < LICH_SU_TOI_DA and time.time() - doi < LICH_SU_YEN:
        time.sleep(0.5)
        try:
            d = int(chat_web._eval(cdp, sid, "document.body.innerText.length") or 0)
        except Exception:
            d = -1
        if d != dai:
            dai, doi = d, time.time()


def _lay_url_cuoc(cdp, sid) -> str:
    """Lấy URL cuộc trò chuyện hiện tại trên grok.com:
    1. Kiểm tra location.href (nếu đã chuyển sang /c/<id> hoặc /chat/<id>).
    2. Tìm thẻ <a> trỏ vào /chat/ hoặc /c/ trong thanh bên hoặc thanh điều hướng.
    3. Gọi API nội bộ `/rest/app-chat/conversations?pageSize=1` để lấy cuộc mới nhất của tài khoản."""
    try:
        u = str(chat_web._eval(cdp, sid, "location.href") or "")
        if CUOC_RE.match(u):
            return u
    except Exception:
        pass
    try:
        expr = """(() => {
            const a = document.querySelector('a[href*="/chat/"], a[href*="/c/"]');
            return a ? a.href : '';
        })()"""
        u = str(chat_web._eval(cdp, sid, expr) or "")
        if CUOC_RE.match(u):
            return u
    except Exception:
        pass
    try:
        expr = """(async () => {
            const r = await fetch('/rest/app-chat/conversations?pageSize=1', {credentials: 'include'});
            if (!r.ok) return '';
            const d = await r.json().catch(() => null);
            const id = d && Array.isArray(d.conversations) && d.conversations[0] && d.conversations[0].conversationId;
            return id ? ('https://grok.com/chat/' + id) : '';
        })()"""
        res = cdp.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, session=sid, timeout=10)
        u = str((res.get("result") or {}).get("value") or "")
        if CUOC_RE.match(u):
            return u
    except Exception:
        pass
    return ""


# Người dùng (13/11/2026): xoá hết chat trên grok.com rồi chạy quy trình thì Grok "không mở được" cuộc cũ và báo lỗi, phải mở cuộc mới. Cuộc đã xoá có thể: (1) tự chuyển về trang gốc
# (địa chỉ không còn là /c/<mã> cũ), (2) giữ địa chỉ nhưng báo "không tìm thấy" và không có ô chọn file, hoặc (3) không có ô nhập nên `_open` báo lỗi. Cả ba đều coi là cuộc ĐÃ MẤT:
# xoá link đã nhớ và mở trang gốc (cuộc mới). Trước đây trường hợp (1)(2) lọt qua `_open` (trang vẫn có ô nhập) rồi vỡ ở bước tìm ô chọn file.
_CUOC_MAT_RE = re.compile(r"not found|does(?:n'?t| not) exist|has been deleted|no longer (?:exists|available)|không tìm thấy|không tồn tại|đã bị xo[áa]", re.I)
CUOC_MAT_CHU_NGAN = 300        # chỉ tin chữ "không tìm thấy" khi cả trang ngắn hơn chừng này ký tự (cuộc thật có lịch sử dài, lời thoại trong đó không được làm mất cuộc)
CUOC_FILE_CHO = 6.0            # giây chờ ô chọn file xuất hiện trước khi coi cuộc cũ là hỏng
_CUOC_KIEM_SCRIPT = """(() => JSON.stringify({
  href: location.href,
  n: ((document.body && document.body.innerText) || '').length,
  text: ((document.body && document.body.innerText) || '').slice(0, 400),
  file: document.querySelectorAll('input[type=file]').length,
}))()"""
_MA_CUOC_RE = re.compile(r"/(?:c|chat)/([0-9A-Za-z_-]+)")


def _ma_cuoc(url: str) -> str:
    m = _MA_CUOC_RE.search(url or "")
    return m.group(1) if m else ""


def _cuoc_dung_duoc(cdp, sid, muc_tieu: str) -> bool:
    """Sau khi mở link cuộc cũ: trang còn ĐÚNG cuộc đó (không bị đẩy về trang gốc), không báo "không tìm thấy" và có ô chọn file. Không đọc được trạng thái trang thì không kết luận là hỏng."""
    ma = _ma_cuoc(muc_tieu)
    t0 = time.time()
    while True:
        try:
            st = json.loads(chat_web._eval(cdp, sid, _CUOC_KIEM_SCRIPT))
        except Exception:
            return True
        if not isinstance(st, dict):
            return True
        href = str(st.get("href") or "")
        if ma and href and ma not in href:
            return False                                                       # đã chuyển sang trang khác (thường là trang gốc): cuộc đã bị xoá
        if int(st.get("n") or 0) < CUOC_MAT_CHU_NGAN and _CUOC_MAT_RE.search(str(st.get("text") or "")):
            return False
        if int(st.get("file") or 0) > 0:
            return True
        if time.time() - t0 >= CUOC_FILE_CHO:
            return False                                                       # không có ô chọn file: không gửi file được trong cuộc này
        time.sleep(0.5)


def _thu_mo_cuoc_cu(cdp, sid, url: str) -> bool:
    """Mở cuộc `url`; dùng tiếp được thì trả True. Không thì mở trang gốc (cuộc MỚI), xoá link đã nhớ và trả False. Trang gốc cũng lỗi (chưa đăng nhập, Cloudflare) thì đó mới là lỗi thật,
    được ném lên và link cũ được GIỮ (lỗi đó không phải do cuộc cũ)."""
    try:
        _open(cdp, sid, url)
        if _cuoc_dung_duoc(cdp, sid, url):
            _cho_lich_su(cdp, sid)
            return True
    except GrokWebError:
        pass
    _open(cdp, sid)
    clear_last_session_url()
    return False


def _mo_cuoc(cdp, sid, moi: bool = False) -> bool:
    """Mở cuộc trò chuyện đã dùng lần trước (nếu có và không bắt buộc `moi`) rồi trả True; không thì mở trang gốc (cuộc MỚI) và trả False.
    Nếu chưa có `last_session_url` và không bắt buộc `moi`: tìm cuộc trò chuyện gần nhất của tài khoản qua API nội bộ để DÙNG LẠI, tránh mở cuộc mới.
    Cuộc cũ mất (đã bị xoá, bị đẩy về trang gốc, không có ô chọn file) thì xoá link và rơi về trang gốc: xem `_thu_mo_cuoc_cu`."""
    muc_tieu = "" if moi else get_last_session_url()
    if not muc_tieu and not moi:
        _open(cdp, sid)
        cuoc_co_san = _lay_url_cuoc(cdp, sid)
        if cuoc_co_san and _thu_mo_cuoc_cu(cdp, sid, cuoc_co_san):
            set_last_session_url(cuoc_co_san)
            return True
        return False                                                           # không có cuộc nào để dùng lại, hoặc cuộc đó mất: đang ở trang gốc

    if muc_tieu:
        return _thu_mo_cuoc_cu(cdp, sid, muc_tieu)
    _open(cdp, sid)
    return False


def _ma_luot() -> str:
    return "ref-" + secrets.token_hex(5)


def _sau_ma(full: str, ma: str) -> str:
    """Phần chữ của trang nằm SAU tin vừa gửi (sau lần xuất hiện CUỐI của mã `ma`); chưa thấy mã (tin chưa hiện) thì rỗng."""
    i = (full or "").rfind(ma)
    return full[i + len(ma):] if i >= 0 else ""


# ---------------------------------------------------------------- câu trả lời bị TRANG cắt bớt (lỗi AI web #82, 24/11/2026)
# ĐÃ ĐO THẬT: câu trả lời 120 dòng `số|nhãn` (gắn nhãn cảm xúc) của Grok chỉ hiện 40 dòng đầu rồi một đoạn "80 more rows not shown." (một thẻ `p` thường, không có nút
# mở rộng, 80 dòng còn lại KHÔNG có trong DOM), trong khi chữ gốc của câu trả lời đọc qua API đọc của chính trang (`response-node` + `load-responses`) có đủ 120 dòng. Code cũ
# đọc `innerText` nên chỉ đếm được 40/120 dòng và báo "sai định dạng" 2 lần liền dù cả hai lần Grok đều trả đúng. Mọi câu trả lời nhiều dòng đều có thể bị: dịch 60 dòng,
# gắn nhãn 120 dòng, đọc chữ trên hình, nghe âm thanh (nghe còn NHẬN bản cụt sau `NGHE_YEN_LANG` giây vì có dòng mà không thấy DONE). Nên khi trang có dấu cắt bớt thì đọc
# chữ gốc qua API và dùng nó thay chữ của trang. Chữ "N more rows not shown" là tiếng Anh dù giao diện tiếng Việt; dạng tiếng Việt trong biểu thức là đoán, chưa thấy.
_CAT_BOT_RE = re.compile(r"\d+\s+more\s+(?:rows?|lines?)\s+not\s+shown|\d+\s+(?:dòng|hàng)\s+(?:khác\s+)?(?:không|chưa)\s+(?:được\s+)?hiển\s+thị", re.I)
_API_TRA_LOI = """(async (ma) => {
  const id = (location.pathname.match(/\\/(?:c|chat)\\/([0-9A-Za-z_-]+)/) || [])[1];
  if (!id) return JSON.stringify({loi: 'không thấy mã cuộc trò chuyện'});
  const r = await fetch('/rest/app-chat/conversations/' + id + '/response-node?includeThreads=true', {credentials: 'include'});
  if (!r.ok) return JSON.stringify({loi: 'response-node ' + r.status});
  const nut = ((await r.json().catch(() => null)) || {}).responseNodes || [];
  const ids = nut.slice(-8).map((n) => n.responseId).filter(Boolean);
  if (!ids.length) return JSON.stringify({loi: 'cuộc trò chuyện rỗng'});
  const r2 = await fetch('/rest/app-chat/conversations/' + id + '/load-responses', {method: 'POST', credentials: 'include',
    headers: {'content-type': 'application/json'}, body: JSON.stringify({responseIds: ids})});
  if (!r2.ok) return JSON.stringify({loi: 'load-responses ' + r2.status});
  const ds = ((await r2.json().catch(() => null)) || {}).responses || [];
  const ai = (x) => String(x.sender || '').toLowerCase() === 'assistant';
  const hoi = [...ds].reverse().find((x) => !ai(x) && String(x.message || '').includes(ma));
  if (!hoi) return JSON.stringify({loi: 'không thấy tin có mã của lượt này'});
  const tl = [...ds].reverse().find((x) => ai(x) && x.parentResponseId === hoi.responseId);
  if (!tl) return JSON.stringify({loi: 'chưa có câu trả lời'});
  return JSON.stringify({msg: String(tl.message || ''), partial: !!tl.partial});
})(__MA__)"""


def _tra_loi_qua_api(cdp, sid, ma: str) -> str | None:
    """Chữ gốc (markdown) câu trả lời của lượt có mã `ma`, đọc qua API đọc của grok.com (chỉ đọc, cùng phiên của trang). None khi chưa có câu trả lời, câu trả lời còn
    đang viết (`partial`) hoặc API lỗi; không bao giờ ném lỗi (người gọi giữ chữ của trang)."""
    try:
        r = cdp.call("Runtime.evaluate", {"expression": _API_TRA_LOI.replace("__MA__", json.dumps(ma)), "awaitPromise": True, "returnByValue": True},
                     session=sid, timeout=20)
        d = json.loads(((r or {}).get("result") or {}).get("value") or "{}")
    except Exception:
        return None
    if not isinstance(d, dict) or d.get("partial") or not isinstance(d.get("msg"), str) or not d["msg"].strip():
        return None
    return d["msg"]


class _DocDayDu:
    """Chữ để đọc câu trả lời của MỘT lượt: chữ của trang, hoặc chữ gốc qua API khi trang cắt bớt (`_CAT_BOT_RE`). Chỉ hỏi API khi chữ trang đã đứng yên `YEN` giây,
    mỗi bản chữ trang một lần (chữ trang đổi thì hỏi lại)."""
    YEN = 1.5

    def __init__(self, ma: str):
        self.ma, self.cu, self.day = ma, None, None

    def chu(self, cdp, sid, cur: str, yen: float) -> str:
        if yen < self.YEN or not _CAT_BOT_RE.search(cur or ""):
            return cur
        if cur != self.cu:
            self.cu, self.day = cur, _tra_loi_qua_api(cdp, sid, self.ma)
        return self.day or cur


# Chữ giao diện có thể đứng sau tin vừa gửi khi AI chưa trả lời gì (nút thu gọn tin dài, tên AI, chế độ trả lời, dòng ghi chú cuối trang của Qwen).
_CHI_GIAO_DIEN_RE = re.compile(r"^(?:\s|Hiển thị thêm|Show more|Grok|Qwen|Nhanh|Fast|Chuyên gia|Expert|Tự động|Auto|Grok đã trả lời xong|"
                               r"AI-generated content may not be accurate\.?)*$", re.I)


def phan_sau_loi_nho(cur: str, prompt: str) -> str | None:
    """Phần chữ nằm SAU lời nhờ vừa gửi trong `cur` (chữ sau mã của lượt, trang hiện lại cả lời nhờ): tìm đuôi dòng cuối của lời nhờ (40 ký tự). Không thấy thì None.
    Dùng để trích ĐÚNG câu trả lời vào thông báo lỗi (lỗi AI web #82, #83 chỉ trích được chính lời nhờ) và để chỉ tìm thông báo của trang trong phần trả lời."""
    dong = [x.strip() for x in (prompt or "").splitlines() if x.strip()]
    if not dong:
        return None
    duoi = dong[-1][-40:]
    i = (cur or "").rfind(duoi)
    return cur[i + len(duoi):] if i >= 0 else None


def chi_co_tin_gui(cur: str, prompt: str) -> bool:
    """Trang chỉ có tin vừa gửi (cộng chữ giao diện): AI CHƯA viết chữ nào của câu trả lời."""
    phan = phan_sau_loi_nho(cur, prompt)
    return phan is not None and bool(_CHI_GIAO_DIEN_RE.match(phan))


def loi_khong_nhan(label: str, cur: str, prompt: str, done, yen: int) -> str:
    """Câu báo lỗi khi chữ của trang đứng yên `yen` giây mà `done` vẫn chưa nhận (Grok, Qwen hỏi bằng chữ): trích phần trả lời, không trích lời nhờ; chỉ có tin vừa gửi
    (cộng chữ giao diện) thì là "không phản hồi" thay vì "sai định dạng"."""
    phan = phan_sau_loi_nho(cur, prompt)
    if chi_co_tin_gui(cur, prompt):
        return f"{label} không phản hồi: trang chỉ có tin vừa gửi, đứng yên {yen} giây."
    doan = phan if phan is not None else cur
    can, dem = getattr(done, "can", None), getattr(done, "dem", None)
    try:
        co = int(dem(doan)) if can and dem is not None else 0
    except Exception:
        co = 0
    if 0 < co < can:
        if _CAT_BOT_RE.search(doan):           # lỗi #82: trang chỉ hiện một phần câu trả lời ("80 more rows not shown") và không đọc được chữ gốc
            return f"{label} trả lời nhưng trang cắt bớt câu trả lời: chỉ đọc được {co}/{can} dòng ({chat_web.tom_tat_tra_loi(doan, can)})."
        # Lỗi AI web #120 (06/12/2026): Qwen dừng ở dòng 50/120 gắn nhãn cảm xúc (cụt giữa chữ), từng bị báo "sai định dạng" như thể AI trả sai kiểu
        return f"{label} dừng giữa câu trả lời: mới có {co}/{can} dòng, chữ đứng yên {yen} giây ({chat_web.tom_tat_tra_loi(doan, can)})."
    tom = chat_web.tom_tat_tra_loi(doan, can, dem)
    return f"{label} trả lời sai định dạng ({tom})."


def _do_dinh_kem(cdp, sid) -> tuple:
    """(số file đính kèm, {trạng thái: số}, nút Gửi bật?) của trang: dùng làm MỨC NỀN trước khi đính để trừ đi file của các tin cũ trong lịch sử."""
    try:
        st = json.loads(chat_web._eval(cdp, sid, _OCR_ATTACH_SCRIPT))
    except Exception:
        st = {}
    return int(st.get("n") or 0), dict(st.get("by") or {}), st.get("send")


def _tang(by: dict, nen: dict) -> dict:
    return {k: v - nen.get(k, 0) for k, v in by.items() if v - nen.get(k, 0) > 0}


@theo_doi("grok", "kiểm tra kết nối")
def check() -> dict:
    """Kiểm tra không gửi gì: nạp cookie, mở trang, xác nhận đã đăng nhập và thấy ô nhập. Thành công thì ghi `logged_in_at`. Trả {ok, ms, files}."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        st = _open(cdp, sid, that=True)
        if _session is not None:
            _session["used"] = time.time()
    except GrokWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000), "files": st.get("files") or []}


# ---------------------------------------------------------------- đọc chữ trên ảnh (NƠI CHÍNH, DeepSeek phụ: xem doc_chu._read_batches)
# Đã dò thật 12/11/2026 (tài khoản đã đăng nhập bằng cửa sổ, giao diện tiếng Việt, ảnh dải tự tạo): `input[type=file]` có sẵn từ lúc mở trang và nhận NHIỀU file; mỗi ảnh là một thẻ
# `[data-attachment]` có `data-state` = "uploading" rồi "ready" (hình thu nhỏ đổi từ `blob:` sang địa chỉ assets.grok.com); nút "Gửi" (aria-label) chỉ bật khi MỌI ảnh `ready`.
# Đính 100 ảnh (mức tối đa người dùng nói) lên hết sau 11,5 giây; gửi lời nhờ dạng dòng chữ thuần (`chat_web.OCR_REPLY_LINES`) rồi Enter: 8 ảnh (32 dải) trả lời sau 15 giây,
# 100 ảnh (400 dải) sau 64 giây, ĐÚNG 100%. (Meta AI chỉ 10 file/tin, 38 đến 273 giây.) Mỗi lần mở trang gốc grok.com là một cuộc trò chuyện MỚI.
OCR_IMAGES_MAX = 100           # số ảnh tối đa mỗi tin gửi Grok (người dùng nói và đã đo 100 ảnh lên được)
OCR_UPLOAD_TIMEOUT = 180       # giây chờ mọi ảnh tải lên xong (nút Gửi bật)
OCR_ANSWER_TIMEOUT = 420       # giây chờ câu trả lời
_OCR_ATTACH_SCRIPT = """(() => {
  const at = [...document.querySelectorAll('[data-attachment]')];
  const by = {};
  at.forEach((a) => { const k = a.getAttribute('data-state') || '?'; by[k] = (by[k] || 0) + 1; });
  const send = [...document.querySelectorAll('button')].find((b) => b.offsetParent !== null && /^(gửi|send|submit)$/i.test((b.getAttribute('aria-label') || '').trim()));
  return JSON.stringify({n: at.length, by: by, send: send ? !(send.disabled || send.getAttribute('aria-disabled') === 'true') : null});
})()"""
_OCR_GIOI_HAN = re.compile(r"đã đạt giới hạn|đạt giới hạn sử dụng|reached (your|the) (usage )?limit|usage limit|too many requests|rate limit", re.I)


@theo_doi("grok", "đọc chữ trên hình")
def ocr_images(images: list, languages: str = "Chinese", counts: list | None = None, kiem_tra_huy=None) -> list:
    """Đọc chữ in trên các dải hình bằng Grok (cùng ảnh xếp dải và cùng cách đánh số với `chat_web.ocr_images`, để thay thế nhau được). DÙNG LẠI cuộc trò chuyện của lần trước (xem `_mo_cuoc`), chỉ mở cuộc mới khi cuộc cũ không dùng tiếp được.
    Trả một chuỗi cho MỖI DẢI (rỗng nếu không có chữ). Lỗi là GrokWebError. `kiem_tra_huy()` được gọi mỗi vòng chờ và tự ném lỗi khi người dùng huỷ."""
    import shutil
    import tempfile
    from pathlib import Path
    if not images:
        return []
    counts = list(counts) if counts else [1] * len(images)
    if len(counts) != len(images):
        raise GrokWebError("Số dải của từng ảnh không khớp số ảnh.")
    if len(images) > OCR_IMAGES_MAX:
        raise GrokWebError(f"Chỉ gửi được tối đa {OCR_IMAGES_MAX} ảnh mỗi lần cho {LABEL}.")
    n = sum(counts)
    prompt = chat_web.ocr_prompt(len(images), counts, languages, reply=chat_web.OCR_REPLY_LINES, note="")
    prompt += "\nThis conversation may contain earlier images and answers: ignore them, only the images attached to THIS message count."   # cuộc trò chuyện được dùng lại nên có lịch sử
    tmp = Path(tempfile.mkdtemp(prefix="grok_ocr_"))
    try:
        paths = []
        for i, data in enumerate(images, 1):
            if not isinstance(data, (bytes, bytearray)) or not data or len(data) > chat_web.MAX_IMAGE_BYTES:
                raise GrokWebError("Ảnh đính kèm rỗng hoặc quá lớn.")
            duoi = ".png" if bytes(data[:4]) == b"\x89PNG" else ".jpg"
            p = tmp / f"khung-{i:03d}{duoi}"
            p.write_bytes(bytes(data))
            paths.append(str(p).replace("\\", "/"))
        if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
            raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
        try:
            cdp, sid = _page()
            dung_lai = _mo_cuoc(cdp, sid)                                     # cuộc trò chuyện lần trước; chưa có hoặc không mở được thì trang gốc (cuộc mới)
            try:
                return _ocr_trong_trang(cdp, sid, paths, len(images), prompt, n, kiem_tra_huy, dung_lai)
            except GrokCuocKhongDung:
                if not dung_lai:
                    raise
                clear_last_session_url()                                      # cuộc cũ đầy hoặc không trả lời đúng: bỏ nó, hỏi lại ĐÚNG MỘT lần trong cuộc mới
                _mo_cuoc(cdp, sid, moi=True)
                return _ocr_trong_trang(cdp, sid, paths, len(images), prompt, n, kiem_tra_huy, False)
        except GrokWebError as e:
            _set_last(False, str(e))
            raise
        except RuntimeError:
            raise
        except Exception as e:
            try:
                _close_session()
            except Exception:
                pass
            err = GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
            _set_last(False, str(err))
            raise err from None
        finally:
            _browser_lock.release()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _ocr_trong_trang(cdp, sid, paths: list, so_anh: int, prompt: str, n: int, kiem_tra_huy, dung_lai: bool) -> list:
    """Phần đính ảnh, gửi và chờ trả lời của `ocr_images` trên trang đã mở (cuộc cũ hoặc mới). Chỉ đọc chữ SAU tin vừa gửi. `dung_lai`: cuộc cũ báo đầy/quá dài thì ném `GrokCuocKhongDung`."""
    cdp.call("DOM.enable", session=sid)
    doc = cdp.call("DOM.getDocument", {"depth": 1}, session=sid)
    node = cdp.call("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"}, session=sid).get("nodeId")
    if not node:
        if dung_lai:
            raise GrokCuocKhongDung("cuộc trò chuyện cũ không có ô chọn file (có thể đã bị xoá)")   # người gọi mở cuộc mới và hỏi lại một lần
        raise GrokWebError("Không thấy ô chọn file của Grok: giao diện trang có thể đã đổi.")
    n0, nen, _ = _do_dinh_kem(cdp, sid)                                       # mức nền: ảnh đính kèm của các tin cũ trong lịch sử không được tính
    cdp.call("DOM.setFileInputFiles", {"files": paths, "nodeId": node}, session=sid)
    t0 = time.time()
    while time.time() - t0 < OCR_UPLOAD_TIMEOUT:                               # mọi thẻ ảnh mới `ready` và nút Gửi bật
        if kiem_tra_huy:
            kiem_tra_huy()
        n_ht, by, gui = _do_dinh_kem(cdp, sid)
        moi = _tang(by, nen)
        la = sorted(k for k in moi if k not in ("uploading", "ready"))
        if la:
            raise GrokWebError(f"{LABEL} báo lỗi khi tải ảnh lên (trạng thái \"{la[0]}\" ở {moi[la[0]]} ảnh).")
        if n_ht - n0 >= so_anh and moi.get("ready", 0) >= so_anh and gui:
            break
        time.sleep(0.5)
    else:
        raise GrokWebError(f"{LABEL} chưa nhận xong {so_anh} ảnh (quá nhiều, quá lớn hoặc bị từ chối).")
    chat_web._eval(cdp, sid, _js("(() => { const e = [...document.querySelectorAll(__INPUT__)].find((x) => x.offsetParent !== null); if (e) e.focus(); return !!e; })()"))
    ma = _ma_luot()                                                            # chỉ đọc chữ SAU tin chứa mã này, không nhầm với lịch sử của cuộc cũ
    cdp.call("Input.insertText", {"text": f"({ma})\n{prompt}"}, session=sid, timeout=30)
    time.sleep(0.8)
    chat_web._press_enter(cdp, sid)
    t_send, last, changed = time.time(), "", time.time()
    doc = _DocDayDu(ma)                                                        # trang cắt bớt câu trả lời dài ("N more rows not shown"): đọc chữ gốc qua API
    while time.time() - t_send < OCR_ANSWER_TIMEOUT:
        if kiem_tra_huy:
            kiem_tra_huy()
        time.sleep(1.0)
        cur = _sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        if cur != last:
            last, changed = cur, time.time()
            continue
        cur = doc.chu(cdp, sid, cur, time.time() - changed)
        out, done = chat_web.parse_ocr_reply(cur, n)
        if done and time.time() - changed >= 2.0:                              # thấy dòng DONE và chữ đã đứng yên
            _set_last(True)
            _xoa_het_luot()                                                    # hỏi được tức là Grok còn lượt
            if _session is not None:
                _session["used"] = time.time()
            ket_thuc = _lay_url_cuoc(cdp, sid)
            if ket_thuc:
                set_last_session_url(ket_thuc)   # lưu url cuộc trò chuyện hiện tại để các lần hỏi sau tiếp tục trong cùng cuộc
            return out
        if time.time() - t_send > 20 and _OCR_GIOI_HAN.search(cur):
            raise _het_luot()
        if dung_lai and not done and time.time() - changed >= 5.0 and _CUOC_KHONG_DUNG.search(cur):
            raise GrokCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
    loi = f"{LABEL} không trả lời đúng định dạng sau {OCR_ANSWER_TIMEOUT} giây."
    raise (GrokCuocKhongDung(loi) if dung_lai else GrokWebError(loi))


# ---------------------------------------------------------------- hỏi bằng CHỮ: AI dịch dự phòng (20/11/2026)
# Người dùng (20/11/2026): dịch theo thứ tự ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen (xem `dich.trinh_web_san_sang`). Dùng lại cuộc trò chuyện như đọc chữ / nghe
# (`_mo_cuoc`), chỉ đọc chữ SAU mã của lượt.
CHU_TRA_LOI = 300          # giây chờ câu trả lời mặc định
CHU_SAI_DINH_DANG = 60     # trang đã trả lời (chữ đứng yên chừng này giây) mà `done` vẫn chưa nhận: bỏ, báo sai định dạng


def dich_bat() -> bool:
    """Công tắc "dùng Grok để dịch khi các AI đứng trước lỗi" (mặc định bật)."""
    return _read_config().get("dich") is not False


def set_dich(on: bool) -> dict:
    _update_config(dich=bool(on))
    return status()


@theo_doi("grok", "dịch")
def hoi_chu(prompt: str, done, timeout: float | None = None) -> str:
    """Gửi MỘT tin chữ (`(mã)` + `prompt`), chờ tới khi `done(chữ sau mã)` nhận và chữ đứng yên, rồi trả chữ đó (còn phần sau mã của chính tin vừa gửi: người gọi chỉ đọc
    các dòng đúng định dạng). Lỗi là GrokWebError (hết lượt là GrokHetLuot)."""
    han = int(timeout or CHU_TRA_LOI)
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        dung_lai = _mo_cuoc(cdp, sid)
        try:
            return _hoi_chu_trong_trang(cdp, sid, prompt, done, han, dung_lai)
        except GrokCuocKhongDung:
            if not dung_lai:
                raise
            clear_last_session_url()                                          # cuộc cũ đầy: hỏi lại ĐÚNG MỘT lần trong cuộc mới
            _mo_cuoc(cdp, sid, moi=True)
            return _hoi_chu_trong_trang(cdp, sid, prompt, done, han, False)
    except GrokWebError as e:
        _set_last(False, str(e))
        raise
    except RuntimeError:
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()


def _hoi_chu_trong_trang(cdp, sid, prompt: str, done, han: int, dung_lai: bool) -> str:
    chat_web._eval(cdp, sid, _js("(() => { const e = [...document.querySelectorAll(__INPUT__)].find((x) => x.offsetParent !== null); if (e) e.focus(); return !!e; })()"))
    ma = _ma_luot()
    cdp.call("Input.insertText", {"text": f"({ma})\n{prompt}"}, session=sid, timeout=30)
    time.sleep(0.8)
    chat_web._press_enter(cdp, sid)
    t_send, last, changed = time.time(), "", time.time()
    doc = _DocDayDu(ma)                                                        # lỗi #82: trang chỉ hiện 40/120 dòng ("80 more rows not shown"), đọc chữ gốc qua API
    while time.time() - t_send < han:
        time.sleep(1.0)
        cur = _sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        now = time.time()
        if cur != last:
            last, changed = cur, now
            continue
        cur = doc.chu(cdp, sid, cur, now - changed)
        yen, xong = now - changed, done(cur)
        if xong and yen >= 2.0:
            _set_last(True)
            _xoa_het_luot()
            if _session is not None:
                _session["used"] = time.time()
            ket_thuc = _lay_url_cuoc(cdp, sid)
            if ket_thuc:
                set_last_session_url(ket_thuc)
            return cur
        if not xong and now - t_send > 20 and _OCR_GIOI_HAN.search(cur):    # chỉ khi chưa có câu trả lời: bản dịch có thể chứa chữ "đạt giới hạn"
            raise _het_luot()
        if not xong and dung_lai and yen >= 5.0 and _CUOC_KHONG_DUNG.search(cur):
            raise GrokCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
        if cur and yen >= CHU_SAI_DINH_DANG:
            raise GrokWebError(loi_khong_nhan(LABEL, cur, prompt, done, int(yen)))
    loi = f"{LABEL} không trả lời xong sau {han} giây."
    raise (GrokCuocKhongDung(loi) if dung_lai else GrokWebError(loi))


# ---------------------------------------------------------------- nghe âm thanh (lời gốc + cảm xúc, xem phu_de_grok)
# Người dùng (13/11/2026): "Grok nghe được âm thanh". Cùng cách đính file với `ocr_images` (ô `input[type=file]` có sẵn, thẻ `[data-attachment]` có `data-state`, nút Gửi chỉ bật khi file
# đã tải xong), nhưng chỉ MỘT file âm thanh (mp3) mỗi tin và câu trả lời là các dòng `giây | cảm xúc | câu` rồi một dòng `DONE`. CHƯA đo trên grok.com thật: chưa biết trang có nhận mp3,
# giới hạn dung lượng hay thời lượng, Grok báo mốc giờ chính xác tới đâu (xem MEMORY.md mục "Grok nghe âm thanh"); file bị từ chối thì thẻ không hiện, nút Gửi không bật và hàm báo
# lỗi rõ sau `NGHE_UPLOAD_TIMEOUT`. Mỗi lần mở trang gốc grok.com là một cuộc trò chuyện MỚI.
NGHE_UPLOAD_TIMEOUT = 300      # giây chờ file tải lên xong (nút Gửi bật)
NGHE_GIAY_MOI_MB = 6           # hạn chờ tải lên tăng theo dung lượng: mỗi MB thêm chừng này giây (file 43 MB = 3 giờ mp3 32 kbps thì ~260 giây, nên vẫn lấy mức 300 giây ở trên làm sàn)
NGHE_ANSWER_TIMEOUT = 900      # giây chờ câu trả lời (tối thiểu)
NGHE_HE_SO_TRA_LOI = 0.5       # file dài thì chờ tối đa `do_dai` x hệ số này (mỗi giây âm thanh cho Grok nửa giây nghe và viết), nếu lớn hơn mức tối thiểu
NGHE_YEN_LANG = 30.0           # có dòng đúng định dạng mà chưa thấy DONE: chữ đứng yên chừng này giây thì coi là xong
NGHE_KHONG_DONG = 180.0        # chưa có dòng nào đúng định dạng mà chữ đứng yên chừng này giây: Grok không nghe/không làm theo yêu cầu, báo lỗi thay vì chờ hết giờ
NGHE_DONE_RE = re.compile(r"(?m)^[\s>*`]*DONE[\s*`.]*$")
NGHE_DONG_RE = re.compile(r"(?m)^[\s>*\-`|\[]*\d+(?::\d{1,2}){0,2}(?:[.,]\d+)?\s*s?[\]*`]*\s*\|[^|\n]*\|\s*\S")
NGHE_LAI_TOI_DA = 3           # số lần thử lại tối đa khi câu đầu tiên > kiem_tra_cau_dau giây (mỗi lần gửi lại văn bản trong cùng cuộc, không upload file lại)


@theo_doi("grok", "nghe âm thanh")
def nghe_am_thanh(path: str, prompt: str, kiem_tra_huy=None, theo_doi=None, do_dai: float | None = None,
                  kiem_tra_cau_dau: float | None = None) -> str:
    """Gửi MỘT file âm thanh và lời nhờ `prompt` cho Grok (cuộc trò chuyện mới), chờ Grok nghe xong rồi trả toàn bộ chữ trên trang (có ít nhất một dòng `giây | cảm xúc | câu`, hoặc dòng `DONE`
    khi đoạn không có lời). Người gọi (`phu_de_grok.parse`) tự đọc các dòng. `theo_doi(chữ)` báo tiến độ; `kiem_tra_huy()` được gọi mỗi vòng chờ và tự ném lỗi khi người dùng huỷ. Lỗi là GrokWebError.
    `do_dai` (giây âm thanh, nếu biết) kéo dài hạn chờ trả lời cho file dài; hạn chờ tải lên tăng theo dung lượng file. Câu trả lời có dòng nhưng chưa có `DONE` mà đứng yên `NGHE_YEN_LANG` giây
    vẫn được trả về (người gọi phải tự kiểm tra có `DONE` hay không để biết câu trả lời có bị cụt giữa chừng).
    `kiem_tra_cau_dau` (giây, nếu truyền): sau khi nhận kết quả, nếu câu đầu tiên xuất hiện muộn hơn chừng này giây thì nhờ Grok xem lại trong cùng cuộc (không upload file lại),
    tối đa `NGHE_LAI_TOI_DA` lần; lần cuối dù vẫn muộn vẫn chấp nhận."""
    from pathlib import Path
    if not Path(path).is_file():
        raise GrokWebError("Không thấy file âm thanh để gửi cho Grok.")
    han_tai_len = max(NGHE_UPLOAD_TIMEOUT, int(Path(path).stat().st_size / 1_000_000 * NGHE_GIAY_MOI_MB))
    han_tra_loi = max(NGHE_ANSWER_TIMEOUT, int((do_dai or 0) * NGHE_HE_SO_TRA_LOI))
    path = str(path).replace("\\", "/")
    bao = theo_doi or (lambda _t: None)
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        bao("đang mở grok.com...")
        dung_lai = _mo_cuoc(cdp, sid)                                         # cuộc trò chuyện lần trước; chưa có hoặc không mở được thì trang gốc (cuộc mới)
        try:
            text = _nghe_trong_trang(cdp, sid, path, prompt, kiem_tra_huy, bao, han_tai_len, han_tra_loi, dung_lai)
        except GrokCuocKhongDung as e:
            if not dung_lai:
                raise
            clear_last_session_url()                                          # cuộc cũ đầy hoặc không trả lời đúng: bỏ nó, hỏi lại ĐÚNG MỘT lần trong cuộc mới
            bao(f"cuộc trò chuyện cũ không dùng tiếp được ({str(e)[:80]}), mở cuộc mới...")
            _mo_cuoc(cdp, sid, moi=True)
            text = _nghe_trong_trang(cdp, sid, path, prompt, kiem_tra_huy, bao, han_tai_len, han_tra_loi, False)
        # --- Kiểm tra câu đầu xuất hiện quá muộn, thử lại trong cùng cuộc (không upload file) ---
        if kiem_tra_cau_dau is not None:
            text = _thu_lai_neu_cau_dau_muon(cdp, sid, text, kiem_tra_cau_dau, kiem_tra_huy, bao, han_tra_loi)
        return text
    except GrokWebError as e:
        _set_last(False, str(e))
        raise
    except RuntimeError:
        raise                                                                  # huỷ ("Đã huỷ") đi thẳng lên tác vụ
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()


def _nghe_lai_trong_trang(cdp, sid, prompt_lai: str, kiem_tra_huy, bao, han_tra_loi: int) -> str:
    """Gửi chỉ văn bản `prompt_lai` vào cuộc ĐANG MỞ (không upload file — file đã có trong lịch sử cuộc), chờ Grok trả lời.
    Phải gọi khi đã giữ `_browser_lock`. Trả chuỗi chữ trên trang SAU tin vừa gửi."""
    bao("Grok đang xem lại (không upload file lại)...")
    chat_web._eval(cdp, sid, _js("(() => { const e = [...document.querySelectorAll(__INPUT__)].find((x) => x.offsetParent !== null); if (e) e.focus(); return !!e; })()"))
    ma = _ma_luot()
    cdp.call("Input.insertText", {"text": f"({ma})\n{prompt_lai}"}, session=sid, timeout=30)
    time.sleep(0.8)
    chat_web._press_enter(cdp, sid)
    bao("Grok đang trả lời lại...")
    t_send, last, changed = time.time(), "", time.time()
    doc = _DocDayDu(ma)                                                        # trang cắt bớt câu trả lời dài: đọc chữ gốc qua API, kẻo nhận bản cụt sau NGHE_YEN_LANG
    while time.time() - t_send < han_tra_loi:
        if kiem_tra_huy:
            kiem_tra_huy()
        time.sleep(1.0)
        cur = _sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        now = time.time()
        if cur != last:
            last, changed = cur, now
            n = len(NGHE_DONG_RE.findall(cur))
            if n:
                bao(f"Grok đang trả lời lại ({n} câu)...")
            continue
        yen = now - changed
        cur = doc.chu(cdp, sid, cur, yen)
        n = len(NGHE_DONG_RE.findall(cur))
        if (NGHE_DONE_RE.search(cur) and yen >= 2.0) or (n and yen >= NGHE_YEN_LANG):
            _set_last(True)
            _xoa_het_luot()                                                    # hỏi được tức là Grok còn lượt
            if _session is not None:
                _session["used"] = time.time()
            ket_thuc = _lay_url_cuoc(cdp, sid)
            if ket_thuc:
                set_last_session_url(ket_thuc)
            return cur
        if now - t_send > 20 and _OCR_GIOI_HAN.search(cur):
            raise _het_luot()
    raise GrokWebError(f"{LABEL} không trả lời lại sau {han_tra_loi // 60} phút.")


def _thu_lai_neu_cau_dau_muon(cdp, sid, text: str, nguong: float, kiem_tra_huy, bao, han_tra_loi: int) -> str:
    """Nếu câu đầu tiên trong `text` xuất hiện muộn hơn `nguong` giây: nhờ Grok xem lại audio đã có trong cuộc (không upload lại),
    tối đa `NGHE_LAI_TOI_DA` lần; lần cuối dù vẫn muộn vẫn chấp nhận. Phải gọi khi đang giữ `_browser_lock`."""
    import re as _re
    _MOC_RE = re.compile(r"(?m)^[\s>*\-`|\[]*(\d+(?::\d{1,2}){0,2}(?:[.,]\d+)?)\s*s?[\]*`]*\s*\|")

    def _cau_dau_giay(t: str) -> float | None:
        """Trả giây của câu đầu tiên trong text, hoặc None nếu không có dòng hợp lệ."""
        for m in _MOC_RE.finditer(t):
            raw = m.group(1).replace(",", ".")
            parts = raw.split(":")
            try:
                if len(parts) == 1:
                    return float(parts[0])
                elif len(parts) == 2:
                    return int(parts[0]) * 60 + float(parts[1])
                else:
                    return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            except (ValueError, IndexError):
                continue
        return None

    for lan in range(1, NGHE_LAI_TOI_DA + 1):
        moc = _cau_dau_giay(text)
        if moc is None or moc <= nguong:
            break                                                             # câu đầu OK (hoặc chưa có dòng nào — không retry)
        la_lan_cuoi = (lan == NGHE_LAI_TOI_DA)
        bao(f"Câu đầu Grok trả về ({moc:.3f}s) muộn hơn {nguong}s, nhờ xem lại (lần {lan}/{NGHE_LAI_TOI_DA})...")
        prompt_lai = (
            f"The audio file already in this conversation contains speech from the very beginning.\n"
            f"Your previous answer had the first subtitle at {moc:.3f} seconds which is too late — "
            f"there should be speech starting well before that.\n"
            f"Please listen again to the audio you already have (do NOT ask me to re-upload it) "
            f"and re-transcribe from the START (0.000 seconds). "
            f"Output in the same format as before: SSS.mmm | emotion | sentence, then DONE on the last line."
        )
        try:
            text = _nghe_lai_trong_trang(cdp, sid, prompt_lai, kiem_tra_huy, bao, han_tra_loi)
        except GrokWebError:
            if la_lan_cuoi:
                raise
            raise                                                             # lỗi trình duyệt → không tiếp tục retry
        if la_lan_cuoi:
            break                                                             # lần cuối: chấp nhận dù vẫn muộn
    return text


def _nghe_trong_trang(cdp, sid, path, prompt, kiem_tra_huy, bao, han_tai_len, han_tra_loi, dung_lai) -> str:
    """Phần đính file, gửi và chờ trả lời của `nghe_am_thanh` trên trang đã mở (cuộc cũ hoặc mới). Trả chữ SAU tin vừa gửi. `dung_lai` = đang ở cuộc cũ: nếu cuộc đó báo đầy/quá dài hoặc không
    trả lời đúng định dạng thì ném `GrokCuocKhongDung` để người gọi hỏi lại trong cuộc mới."""
    cdp.call("DOM.enable", session=sid)
    doc = cdp.call("DOM.getDocument", {"depth": 1}, session=sid)
    node = cdp.call("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"}, session=sid).get("nodeId")
    if not node:
        if dung_lai:
            raise GrokCuocKhongDung("cuộc trò chuyện cũ không có ô chọn file (có thể đã bị xoá)")   # người gọi mở cuộc mới và hỏi lại một lần
        raise GrokWebError("Không thấy ô chọn file của Grok: giao diện trang có thể đã đổi.")
    n0, nen, _ = _do_dinh_kem(cdp, sid)                                       # mức nền: file đính kèm của các tin cũ trong lịch sử không được tính
    cdp.call("DOM.setFileInputFiles", {"files": [path], "nodeId": node}, session=sid)
    bao("đang tải âm thanh lên...")
    t0 = time.time()
    while time.time() - t0 < han_tai_len:                                      # file mới không còn đang tải và nút Gửi bật (nút chỉ bật khi đã nhận file)
        if kiem_tra_huy:
            kiem_tra_huy()
        n, by, gui = _do_dinh_kem(cdp, sid)
        moi = _tang(by, nen)
        la = sorted(k for k in moi if k not in ("uploading", "ready"))
        if la:
            raise GrokWebError(f"{LABEL} báo lỗi khi tải âm thanh lên (trạng thái \"{la[0]}\").")
        if n > n0 and gui and not moi.get("uploading"):
            break
        time.sleep(0.5)
    else:
        raise GrokWebError(f"{LABEL} chưa nhận xong file âm thanh sau {han_tai_len} giây (quá lớn, định dạng không được nhận hoặc bị từ chối).")
    chat_web._eval(cdp, sid, _js("(() => { const e = [...document.querySelectorAll(__INPUT__)].find((x) => x.offsetParent !== null); if (e) e.focus(); return !!e; })()"))
    ma = _ma_luot()                                                            # mã riêng của lượt này: chỉ đọc chữ nằm SAU tin chứa mã, không nhầm với lịch sử của cuộc cũ
    cdp.call("Input.insertText", {"text": f"({ma})\n{prompt}"}, session=sid, timeout=30)
    time.sleep(0.8)
    chat_web._press_enter(cdp, sid)
    bao("Grok đang nghe...")
    t_send, last, changed = time.time(), "", time.time()
    doc = _DocDayDu(ma)                                                        # trang cắt bớt câu trả lời dài: đọc chữ gốc qua API, kẻo nhận bản cụt sau NGHE_YEN_LANG
    while time.time() - t_send < han_tra_loi:
        if kiem_tra_huy:
            kiem_tra_huy()
        time.sleep(1.0)
        cur = _sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        now = time.time()
        if cur != last:
            last, changed = cur, now
            n = len(NGHE_DONG_RE.findall(cur))
            if n:
                bao(f"Grok đang trả lời ({n} câu)...")
            continue
        yen = now - changed
        cur = doc.chu(cdp, sid, cur, yen)
        n = len(NGHE_DONG_RE.findall(cur))
        if (NGHE_DONE_RE.search(cur) and yen >= 2.0) or (n and yen >= NGHE_YEN_LANG):
            _set_last(True)
            _xoa_het_luot()                                                    # hỏi được tức là Grok còn lượt
            if _session is not None:
                _session["used"] = time.time()
            ket_thuc = _lay_url_cuoc(cdp, sid)
            if ket_thuc:
                set_last_session_url(ket_thuc)                                     # lưu url cuộc trò chuyện hiện tại để các lần hỏi sau tiếp tục trong cùng cuộc
            return cur
        if now - t_send > 20 and _OCR_GIOI_HAN.search(cur):
            raise _het_luot()
        if not n and yen >= 5.0 and dung_lai and _CUOC_KHONG_DUNG.search(cur):
            raise GrokCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
        if not n and yen >= NGHE_KHONG_DONG and now - t_send >= NGHE_KHONG_DONG:
            loi = f"{LABEL} trả lời nhưng không có dòng lời nào đúng định dạng (có thể Grok không nhận hoặc không nghe được file âm thanh). Đoạn cuối trang: \"{cur.strip()[-160:]}\""
            raise (GrokCuocKhongDung(loi) if dung_lai else GrokWebError(loi))
    raise GrokWebError(f"{LABEL} không trả lời xong sau {han_tra_loi // 60} phút.")


# ---------------------------------------------------------------- dọn các cuộc trò chuyện cũ
# Mỗi lần đọc chữ (`ocr_images`) mở MỘT cuộc trò chuyện mới nên lịch sử tài khoản đầy dần. Chạy trong trang grok.com đã đăng nhập, dùng API nội bộ của chính trang.
# ĐÃ ĐO THẬT (12/11/2026): `GET /rest/app-chat/conversations?pageSize=60` trả 200 `{conversations: [{conversationId, title, starred, createTime, modifyTime, temporary, ...}],
# textSearchMatches}`, mới nhất trước. LỆNH XOÁ (`DELETE /rest/app-chat/conversations/<id>`) CHƯA CHẠY THẬT lần nào (xoá chat của tài khoản người dùng cần họ cho phép): nếu trang
# từ chối hoặc đường dẫn khác, hàm báo lỗi kèm mã HTTP (không giả vờ thành công) và danh sách vẫn đúng; chỉnh `_XOA_CUOC` khi biết đường đúng. `dry_run` chỉ đếm, đã chạy được.
CLEAN_QUEUE_TIMEOUT = 120      # giây chờ lượt Grok đang bận (đọc chữ có thể kéo dài vài phút)
CLEAN_TIMEOUT = 240            # giây tối đa cho cả lần dọn (xoá có giãn cách)
CLEAN_FILES_TIMEOUT = 1500     # dọn file: tài khoản đã đo có ~600 file (xoá từng file, ~0,3 giây một file), 240 giây là không đủ
_CLEAN_SCRIPT = """(async (keep, dry) => {
  const out = {ok: false, deleted: 0, would_delete: 0, total: 0, starred: 0};
  const ds = async () => {
    const r = await fetch('/rest/app-chat/conversations?pageSize=60', {credentials: 'include'});
    if (!r.ok) throw new Error('Lấy danh sách cuộc trò chuyện lỗi (HTTP ' + r.status + ').');
    const d = await r.json().catch(() => null);
    if (!d || !Array.isArray(d.conversations)) throw new Error('Danh sách cuộc trò chuyện sai định dạng.');
    return d.conversations.filter((c) => c && c.conversationId);
  };
  const daXoa = new Set();
  try {
    for (let round = 0; round < 8; round++) {
      const all = await ds();
      const lai = all.filter((c) => daXoa.has(c.conversationId));
      if (lai.length) { out.error = 'Đã gửi lệnh xoá nhưng ' + lai.length + ' cuộc vẫn còn trong danh sách (trang không xoá thật).'; return JSON.stringify(out); }
      const thuong = all.filter((c) => !c.starred).sort((a, b) => String(b.modifyTime || '').localeCompare(String(a.modifyTime || '')));
      if (round === 0) { out.total = all.length; out.starred = all.length - thuong.length; }
      const xoa = thuong.slice(keep);
      if (dry) { out.ok = true; out.would_delete = xoa.length; return JSON.stringify(out); }
      if (!xoa.length) break;
      for (const c of xoa) {
        const x = await fetch('/rest/app-chat/conversations/' + encodeURIComponent(c.conversationId), {method: 'DELETE', credentials: 'include'});
        if (!x.ok) { out.error = 'Xoá cuộc trò chuyện lỗi (HTTP ' + x.status + ').'; return JSON.stringify(out); }
        daXoa.add(c.conversationId);
        out.deleted++;
        await new Promise((res) => setTimeout(res, 400));
      }
    }                                                  // vòng sau hỏi lại danh sách: cuộc đã xoá mà còn thấy thì báo lỗi ở đầu vòng
    out.ok = true;
  } catch (e) { out.error = String((e && e.message) || e).slice(0, 200); }
  return JSON.stringify(out);
})"""


def _chay_script_don(script: str, keep: int, dry_run: bool, doi_tuong: str, don_vi: str, timeout: int = CLEAN_TIMEOUT) -> dict:
    """Chạy một script dọn (`_CLEAN_SCRIPT` hoặc `_CLEAN_FILES_SCRIPT`) trong trang grok.com đã đăng nhập; trả dict kết quả của script khi `ok`, còn lại là GrokWebError
    (không giả vờ thành công), kèm số đã xoá trước khi lỗi. `doi_tuong`, `don_vi` chỉ để ghi thông báo ("cuộc trò chuyện"/"cuộc", "file"/"file")."""
    keep = max(0, int(keep))
    with _login_lock:
        if _login["state"] == "waiting":
            raise GrokWebError(f"Đang mở cửa sổ đăng nhập {LABEL}, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=CLEAN_QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        try:
            cdp, sid = _page()
            _open(cdp, sid)
            expr = f"({script})({keep}, {'true' if dry_run else 'false'})"
            raw = cdp.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, session=sid, timeout=timeout)
        except GrokWebError as e:
            _set_last(False, str(e))
            raise
        except Exception as e:
            try:
                _close_session()
            except Exception:
                pass
            raise GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).") from None
        if _session is not None:
            _session["used"] = time.time()
        val = (raw.get("result") or {}).get("value")
        try:
            res = json.loads(val) if isinstance(val, str) else {}
        except ValueError:
            res = {}
        if not res.get("ok"):
            raise GrokWebError(f"Không dọn được {doi_tuong} của {LABEL}: {res.get('error') or 'trang không trả kết quả'} (đã xoá {int(res.get('deleted') or 0)} {don_vi} trước khi lỗi).")
        return res
    finally:
        _browser_lock.release()


def clean_old_sessions(keep: int = 2, dry_run: bool = False) -> dict:
    """Xoá các cuộc trò chuyện cũ trên grok.com, chừa `keep` cuộc gần nhất, không đụng cuộc gắn sao. `dry_run` chỉ đếm. Chưa đăng nhập hoặc trang từ chối là GrokWebError
    (không giả vờ thành công), kèm số cuộc đã xoá trước khi lỗi. Trả {ok, provider, label, deleted, would_delete, kept, total, starred}."""
    res = _chay_script_don(_CLEAN_SCRIPT, keep, dry_run, "cuộc trò chuyện", "cuộc")
    total, deleted = int(res.get("total") or 0), int(res.get("deleted") or 0)
    return {"ok": True, "provider": "grok", "label": LABEL, "dry_run": bool(dry_run), "deleted": deleted, "would_delete": int(res.get("would_delete") or 0),
            "kept": max(0, total - deleted), "total": total, "starred": int(res.get("starred") or 0)}


# ---------------------------------------------------------------- dọn các FILE đã tải lên Grok
# Mỗi lần hỏi (`ocr_images` đính tới 100 ảnh, `nghe_am_thanh` đính mp3) Grok lưu các file đó vào mục "Files" của tài khoản, nên chúng đầy dần cả khi cuộc trò chuyện đã bị xoá.
# Giữ `keep` file mới nhất (mặc định 3), xoá phần còn lại. API của trang CHƯA ĐƯỢC DÒ THẬT (người dùng yêu cầu 13/11/2026): script dưới thử vài đường dẫn liệt kê theo cách đặt tên của
# API này (`/rest/assets...`), dùng đường đầu tiên trả 200 kèm một mảng, rồi tự đối chiếu: xoá xong liệt kê lại, file đã xoá mà còn thì báo lỗi (không giả vờ thành công).
# Kết quả luôn kèm `nguon` (đường liệt kê đã dùng), `khoa_mau` (TÊN các trường của một mục, không có giá trị) và `da_thu` (mã HTTP từng đường) để chỉnh khi trang khác dự đoán.
# `dry_run` chỉ liệt kê và đếm, không gọi lệnh xoá nào.
_CLEAN_FILES_SCRIPT = """(async (keep, dry) => {
  const out = {ok: false, deleted: 0, would_delete: 0, total: 0, nguon: '', khoa_mau: [], da_thu: []};
  const DS = ['/rest/assets?pageSize=100&orderBy=ORDER_BY_LAST_USE_TIME&source=SOURCE_ANY&isLatest=true', '/rest/assets?pageSize=100', '/rest/assets-metadata?pageSize=100'];
  const XOA = (id) => ['/rest/assets/' + encodeURIComponent(id), '/rest/assets-metadata/' + encodeURIComponent(id)];
  const mangCua = (d) => {
    if (Array.isArray(d)) return d;
    if (!d || typeof d !== 'object') return null;
    for (const k of ['assets', 'files', 'items', 'results']) if (Array.isArray(d[k])) return d[k];
    return null;
  };
  const maCua = (a) => String((a && (a.assetId || a.id || a.fileId)) || '');
  const gioCua = (a) => { for (const k of ['lastUseTime', 'modifyTime', 'updateTime', 'createTime', 'createdAt']) { const t = Date.parse(a && a[k]); if (t) return t; } return 0; };
  let nguon = '';
  const lietKe = async () => {
    const tat = [];
    const thu = nguon ? [nguon] : DS;
    for (const base of thu) {
      let token = '', trang = 0, ok = false;
      for (;;) {
        const r = await fetch(base + (token ? (base.includes('?') ? '&' : '?') + 'pageToken=' + encodeURIComponent(token) : ''), {credentials: 'include'});
        if (!nguon) out.da_thu.push(base.split('?')[0] + ' -> HTTP ' + r.status);
        if (!r.ok) break;
        const d = await r.json().catch(() => null);
        const m = mangCua(d);
        if (!m) { if (!nguon) out.da_thu.push(base.split('?')[0] + ' -> sai định dạng'); break; }
        ok = true;
        for (const a of m) if (a && maCua(a)) tat.push(a);
        token = (d && !Array.isArray(d) && d.nextPageToken) || '';
        if (!token || ++trang >= 10 || tat.length >= 1000) break;
      }
      if (ok) { nguon = base; out.nguon = base.split('?')[0]; return tat; }
    }
    throw new Error('Không liệt kê được file của tài khoản (' + out.da_thu.join('; ') + ').');
  };
  try {
    const tatCa = await lietKe();
    const dau = tatCa.filter((a) => !a.isModelGenerated && !a.isDeleted).sort((a, b) => gioCua(b) - gioCua(a));   // chỉ file người dùng tải lên: ảnh do Grok tạo và file đã xoá không đụng tới
    out.total = dau.length;
    out.khoa_mau = dau.length ? Object.keys(dau[0]).slice(0, 30) : [];
    const dem = {};                                    // thống kê gọn để biết trong tài khoản có loại file nào (chỉ ĐẾM theo nguồn/loại, không lấy tên file)
    for (const a of tatCa) { const k = [a.fileSource || '?', a.isModelGenerated ? 'AI-tao' : 'tai-len', String(a.mimeType || '?').split('/')[0], a.isDeleted ? 'da-xoa' : 'con'].join(' | '); dem[k] = (dem[k] || 0) + 1; }
    out.phan_loai = dem;
    const xoa = dau.slice(keep);
    if (dry) { out.ok = true; out.would_delete = xoa.length; return JSON.stringify(out); }
    const daXoa = new Set();
    let duongXoa = 0;
    for (const a of xoa) {
      const id = maCua(a);
      let xong = false, loi = '';
      for (let i = duongXoa; i < 2 && !xong; i++) {
        const x = await fetch(XOA(id)[i], {method: 'DELETE', credentials: 'include'});
        if (x.ok) { xong = true; duongXoa = i; } else { loi = 'HTTP ' + x.status; if (x.status !== 404 && x.status !== 405) break; }
      }
      if (!xong) { out.error = 'Xoá file lỗi (' + loi + ').'; return JSON.stringify(out); }
      daXoa.add(id);
      out.deleted++;
      await new Promise((res) => setTimeout(res, 120));
    }
    if (daXoa.size) {
      const lai = (await lietKe()).filter((a) => daXoa.has(maCua(a)));
      if (lai.length) { out.error = 'Đã gửi lệnh xoá nhưng ' + lai.length + ' file vẫn còn trong danh sách (trang không xoá thật).'; return JSON.stringify(out); }
    }
    out.ok = true;
  } catch (e) { out.error = String((e && e.message) || e).slice(0, 300); }
  return JSON.stringify(out);
})"""


def clean_old_files(keep: int = 3, dry_run: bool = False) -> dict:
    """Xoá các file đã tải lên Grok (ảnh/mp3 AutoReup đính vào khi đọc chữ hoặc nghe), chừa `keep` file mới nhất. `dry_run` chỉ liệt kê và đếm. Chưa đăng nhập hoặc trang từ chối là
    GrokWebError (không giả vờ thành công). Trả {ok, provider, label, deleted, would_delete, kept, total, nguon, khoa_mau, da_thu}; không trả tên file hay nội dung nào."""
    res = _chay_script_don(_CLEAN_FILES_SCRIPT, keep, dry_run, "file đã tải lên", "file", timeout=CLEAN_FILES_TIMEOUT)
    total, deleted = int(res.get("total") or 0), int(res.get("deleted") or 0)
    return {"ok": True, "provider": "grok", "label": LABEL, "dry_run": bool(dry_run), "deleted": deleted, "would_delete": int(res.get("would_delete") or 0),
            "kept": max(0, total - deleted), "total": total, "nguon": str(res.get("nguon") or "")[:80],
            "khoa_mau": [str(k)[:40] for k in (res.get("khoa_mau") or [])][:30], "da_thu": [str(s)[:120] for s in (res.get("da_thu") or [])][:8],
            "phan_loai": {str(k)[:80]: int(v) for k, v in list((res.get("phan_loai") or {}).items())[:30]}}


# ---------------------------------------------------------------- dọn file bằng GIAO DIỆN trang Thư viện (grok.com/library)
# Người dùng (13/11/2026): xoá bằng API chỉ được ~79/597 file rồi dừng (chậm, không rõ vì sao) và họ không thấy gì; họ muốn "script thao tác" menu "⋯" → "Xóa" của trang Thư viện,
# chạy trong cửa sổ Grok ĐÃ ĐĂNG NHẬP của AutoReup (không chạy trên trình duyệt của họ) và nhìn thấy được. Cửa sổ Grok mặc định nằm ngoài màn hình nên các hàm dưới đưa nó vào màn hình.
LIB_URL = "https://grok.com/library?tab=all"
LIB_TAB = "Phương tiện"                                 # người dùng chọn tab "Phương tiện" (13/11/2026); tab "Các tệp" lúc dò không có thẻ nào, tab "Tất cả" có các thẻ file
LIB_TIMEOUT = 60
NUT_MENU_THE = r"^(hanh dong muc|item actions?)$"      # nút "⋯" của MỖI thẻ file (aria-label "Hành động mục", đã dò thật 13/11/2026); khác nút "Hành động cho <cuộc chat>" của thanh bên
MUC_XOA = r"^(xoa|delete)$"                             # mục "Xóa" trong menu của thẻ (đã thấy ở ảnh người dùng gửi)
NUT_XAC_NHAN = r"^(xoa|delete|xac nhan|confirm)$"       # nút xác nhận nếu Grok hỏi lại (CHƯA thấy hộp này: script nhận hộp thoại nếu có, không có thì thôi)
LIB_UI_TIMEOUT = 3600                                   # giây tối đa cho một lần dọn bằng giao diện (~2 đến 3 giây mỗi file)
_LIB_PROBE = """(() => {
  const main = document.querySelector('main') || document.body;
  const vis = (e) => e.offsetParent !== null || e.getClientRects().length > 0;
  const tabs = [...document.querySelectorAll('[role=tab]')].map((t) => ({t: (t.innerText || '').trim(), sel: t.getAttribute('aria-selected')}));
  const btns = [...main.querySelectorAll('button')].filter(vis).map((b) => ({a: (b.getAttribute('aria-label') || '').slice(0, 60), t: (b.innerText || '').trim().slice(0, 30), pop: b.getAttribute('aria-haspopup') || '', top: Math.round(b.getBoundingClientRect().top)}));
  const menuBtn = [...main.querySelectorAll('button')].filter(vis).filter((b) => /hành động|tùy chọn|actions|options|more|thêm/i.test(b.getAttribute('aria-label') || '') || b.getAttribute('aria-haspopup'));
  let html = '';
  if (menuBtn[0]) { let n = menuBtn[0]; for (let i = 0; i < 3 && n.parentElement && n.parentElement !== main; i++) n = n.parentElement; html = n.outerHTML.replace(/\\s+/g, ' ').slice(0, 1800); }
  return JSON.stringify({url: location.pathname + location.search, title: document.title, tabs: tabs, so_nut_menu: menuBtn.length, nut: btns.slice(0, 40), html_the_dau: html});
})()"""
_LIB_MENU_SCRIPT = """(() => {
  const m = [...document.querySelectorAll('[role=menu],[role=dialog],[role=alertdialog]')].filter((e) => e.offsetParent !== null || e.getClientRects().length > 0);
  return JSON.stringify(m.map((e) => ({role: e.getAttribute('role'), items: [...e.querySelectorAll('[role=menuitem],button,[role=option]')].map((i) => (i.innerText || i.getAttribute('aria-label') || '').trim().slice(0, 40)).slice(0, 12), text: (e.innerText || '').trim().slice(0, 200)})));
})()"""
# Toạ độ giữa của phần tử thứ `idx` khớp `sel` (tuỳ chọn lọc theo chữ): {x, y} hoặc null. Cuộn phần tử vào khung nhìn trước khi đo.
_LIB_VITRI_SCRIPT = """((kind, idx, pat) => {
  const vis = (e) => e.offsetParent !== null || e.getClientRects().length > 0;
  const n = (s) => String(s || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').replace(/đ/g, 'd').toLowerCase().replace(/\\s+/g, ' ').trim();
  const re = new RegExp(n(pat));
  let list = [];
  if (kind === 'tab') list = [...document.querySelectorAll('[role=tab]')].filter((e) => re.test(n(e.innerText)));
  else if (kind === 'menu') list = [...document.querySelectorAll('button[aria-haspopup=menu]')].filter(vis).filter((b) => re.test(n(b.getAttribute('aria-label'))));
  else if (kind === 'item') list = [...document.querySelectorAll('[role=menu] [role=menuitem],[role=menuitem]')].filter(vis).filter((e) => re.test(n(e.innerText)));
  else if (kind === 'confirm') list = [...document.querySelectorAll('[role=dialog] button,[role=alertdialog] button')].filter(vis).filter((e) => re.test(n(e.innerText || e.getAttribute('aria-label'))));
  else if (kind === 'dialog') list = [...document.querySelectorAll('[role=dialog],[role=alertdialog]')].filter(vis);
  const e = list[idx];
  if (!e) return JSON.stringify(null);
  if (kind !== 'item' && kind !== 'confirm') e.scrollIntoView({block: 'center'});
  const r = e.getBoundingClientRect();
  let ten = '';                                                     // dấu nhận ra thẻ: tên file (aria-label của nút đứng ngay trước nút menu theo thứ tự DOM), không có thì địa chỉ ảnh của thẻ
  if (kind === 'menu') {
    const all = [...document.querySelectorAll('button')];
    const i = all.indexOf(e);
    const pb = i > 0 ? all[i - 1] : null;
    if (pb && !pb.getAttribute('aria-haspopup')) ten = pb.getAttribute('aria-label') || '';
    if (!ten) { let nd = e; for (let k = 0; k < 6 && nd.parentElement; k++) { nd = nd.parentElement; const im = nd.querySelector('img,video,source'); if (im) { ten = 'img:' + String(im.currentSrc || im.src || '').split('?')[0].slice(-80); break; } } }
  }
  return JSON.stringify({x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), n: list.length, ten: ten.slice(0, 80), selected: e.getAttribute('aria-selected')});
})"""


def _chuot(cdp, sid, x: float, y: float) -> None:
    """Một cú nhấp chuột THẬT (menu Radix chỉ mở khi nhận đủ chuỗi sự kiện chuột)."""
    cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}, session=sid)
    cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1}, session=sid)
    cdp.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}, session=sid)


def _phim(cdp, sid, key: str, code: str, vk: int) -> None:
    for kieu in ("keyDown", "keyUp"):
        cdp.call("Input.dispatchKeyEvent", {"type": kieu, "key": key, "code": code, "windowsVirtualKeyCode": vk}, session=sid)


def _vi_tri(cdp, sid, kind: str, idx: int = 0, pat: str = "") -> dict | None:
    expr = f"({_LIB_VITRI_SCRIPT})({json.dumps(kind)}, {int(idx)}, {json.dumps(pat)})"
    try:
        return json.loads(chat_web._eval(cdp, sid, expr)) or None
    except Exception:
        return None


def _hien_cua_so(cdp, sid, hien: bool) -> None:
    """Đưa cửa sổ Grok vào màn hình (để người dùng xem) hoặc cất ra ngoài màn hình như cũ. Lỗi thì bỏ qua (chỉ là để nhìn).
    Chế độ thu nhỏ (Cài đặt): cửa sổ ở yên taskbar, người dùng tự bấm mở khi muốn xem."""
    if trinh_duyet_chung.bat() and trinh_duyet_chung.thu_nho():
        return
    try:
        w = cdp.call("Browser.getWindowForTarget", {}, session=sid)
        rong, cao = trinh_duyet_chung.cua_so_mot_phan_tu() if hien else (1280, 900)       # hiện cho người dùng xem: 1/4 màn hình; cất đi thì trả về cỡ làm việc 1280x900
        vt = {"left": 60, "top": 40} if hien else {"left": -32000, "top": -32000}
        cdp.call("Browser.setWindowBounds", {"windowId": w["windowId"], "bounds": {**vt, "width": rong, "height": cao, "windowState": "normal"}})
    except Exception:
        pass


def _mo_thu_vien(cdp, sid, tab: str = LIB_TAB) -> None:
    """Mở grok.com/library, chờ các tab hiện ra (qua màn Cloudflare nếu cookie còn), rồi bấm tab `tab`."""
    cdp.call("Page.navigate", {"url": LIB_URL}, session=sid, timeout=PAGE_TIMEOUT)
    t0 = time.time()
    while time.time() - t0 < LIB_TIMEOUT:
        st = _state(cdp, sid)
        if st.get("login_cta"):
            raise GrokWebError(f"Chưa đăng nhập {LABEL}: hãy nhập cookie hoặc bấm Đăng nhập ở thẻ Grok.")
        if st.get("cloudflare") and time.time() - t0 > CLOUDFLARE_CHO:
            _xac_minh.gap()
            raise GrokWebError(MSG_CLOUDFLARE)
        if not st.get("cloudflare") and _vi_tri(cdp, sid, "tab", 0, tab):
            break
        time.sleep(0.7)
    else:
        raise GrokWebError(f"Không thấy tab \"{tab}\" của trang Thư viện: giao diện grok.com có thể đã đổi.")
    for _ in range(4):                                  # cú nhấp đầu lúc trang còn đang dựng có thể không ăn: nhấp rồi kiểm aria-selected, tối đa 4 lần
        p = _vi_tri(cdp, sid, "tab", 0, tab)
        if p and p.get("selected") == "true":
            break
        if p:
            _chuot(cdp, sid, p["x"], p["y"])
        time.sleep(2)
    else:
        raise GrokWebError(f"Bấm tab \"{tab}\" của trang Thư viện nhưng trang không chuyển tab.")
    time.sleep(1.5)


def kham_thu_vien(mo_menu: int | None = None) -> dict:
    """CHỈ ĐỌC. Mở trang Thư viện trong cửa sổ Grok của AutoReup (đưa vào màn hình), bấm tab `LIB_TAB` và trả cấu trúc: các tab, các nút, HTML thẻ đầu tiên. `mo_menu` = số thứ tự
    thẻ muốn mở menu "⋯" (chỉ mở và đọc các mục, KHÔNG bấm mục nào, rồi Escape). Dùng để dò giao diện trước khi viết bước bấm "Xóa"."""
    if not _browser_lock.acquire(timeout=CLEAN_QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    cdp = sid = None
    try:
        try:
            cdp, sid = _page()
            _hien_cua_so(cdp, sid, True)
            _mo_thu_vien(cdp, sid)
            res = json.loads(chat_web._eval(cdp, sid, _LIB_PROBE))
            if mo_menu is not None:
                p = _vi_tri(cdp, sid, "menu", int(mo_menu), NUT_MENU_THE)
                if p:
                    _chuot(cdp, sid, p["x"], p["y"])
                    time.sleep(1.2)
                    res["menu"] = json.loads(chat_web._eval(cdp, sid, _LIB_MENU_SCRIPT))
                    _phim(cdp, sid, "Escape", "Escape", 27)
                else:
                    res["menu"] = "không có nút menu thứ %d" % int(mo_menu)
            return res
        except GrokWebError:
            raise
        except Exception as e:
            try:
                _close_session()
            except Exception:
                pass
            raise GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).") from None
    finally:
        if cdp is not None and _session is not None:
            _session["used"] = time.time()
        _browser_lock.release()


def clean_files_ui(keep: int = 3, toi_da: int | None = None, dry_run: bool = False) -> dict:
    """Xoá file đã tải lên Grok bằng CHÍNH giao diện trang Thư viện (tab `LIB_TAB`, "Phương tiện"): nhấp chuột thật vào nút "⋯" của thẻ thứ `keep + 1`, chọn "Xóa" (và nút xác nhận nếu Grok hỏi),
    chờ thẻ biến mất rồi lặp lại; thẻ xếp mới nhất trước nên 3 thẻ đầu (mặc định) được chừa. Chạy trong cửa sổ Grok đã đăng nhập của AutoReup, được đưa vào màn hình để người dùng xem.
    `toi_da` giới hạn số file xoá trong lần này (thử 1 file trước). `dry_run` chỉ mở trang và đếm thẻ ĐÃ TẢI (danh sách tải dần nên có thể ít hơn tổng). Bấm "Xóa" mà thẻ vẫn còn, hoặc
    không thấy mục "Xóa", là GrokWebError kèm số file đã xoá (không giả vờ thành công)."""
    keep = max(0, int(keep))
    toi_da = None if toi_da is None else max(1, int(toi_da))
    if not _browser_lock.acquire(timeout=CLEAN_QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    cdp = sid = None
    xoa, da_xoa, t0 = 0, [], time.time()
    try:
        try:
            cdp, sid = _page()
            _hien_cua_so(cdp, sid, True)
            _mo_thu_vien(cdp, sid)
            nap_lai = 0
            while time.time() - t0 < LIB_UI_TIMEOUT and (toi_da is None or xoa < toi_da):
                p = _vi_tri(cdp, sid, "menu", keep, NUT_MENU_THE)
                if not p:                                # hết thẻ sau `keep` thẻ đầu: danh sách tải dần nên nạp lại trang một lần xem còn không
                    if nap_lai >= 1:
                        break
                    nap_lai += 1
                    _mo_thu_vien(cdp, sid)
                    continue
                nap_lai = 0
                if dry_run:
                    return {"ok": True, "provider": "grok", "label": LABEL, "dry_run": True, "deleted": 0, "da_tai": p["n"], "would_delete": max(0, p["n"] - keep), "keep": keep, "the_dau": p.get("ten", "")}
                ten = p.get("ten", "")
                _chuot(cdp, sid, p["x"], p["y"])
                time.sleep(0.6)
                muc = _vi_tri(cdp, sid, "item", 0, MUC_XOA)
                if not muc:
                    _phim(cdp, sid, "Escape", "Escape", 27)
                    raise GrokWebError(f"Không thấy mục \"Xóa\" trong menu của file \"{ten}\": giao diện grok.com có thể đã đổi.")
                _chuot(cdp, sid, muc["x"], muc["y"])
                bam_xac_nhan = False
                for _ in range(24):                      # tối đa ~12 giây: bấm xác nhận nếu hộp hiện, rồi chờ thẻ biến mất
                    time.sleep(0.5)
                    if not bam_xac_nhan:
                        xn = _vi_tri(cdp, sid, "confirm", 0, NUT_XAC_NHAN)
                        if xn:
                            _chuot(cdp, sid, xn["x"], xn["y"])
                            bam_xac_nhan = True
                            continue
                    q = _vi_tri(cdp, sid, "menu", keep, NUT_MENU_THE)
                    if not q or q.get("ten") != ten or (not ten and q.get("n") != p.get("n")):
                        break
                else:
                    raise GrokWebError(f"Đã bấm \"Xóa\" file \"{ten}\" nhưng nó vẫn còn trong Thư viện (đã xoá {xoa} file): có thể Grok đòi bước xác nhận khác hoặc từ chối xoá.")
                xoa += 1
                if len(da_xoa) < 5:
                    da_xoa.append(ten)
            return {"ok": True, "provider": "grok", "label": LABEL, "dry_run": False, "deleted": xoa, "keep": keep, "giay": int(time.time() - t0), "vi_du": da_xoa,
                    "het_gio": time.time() - t0 >= LIB_UI_TIMEOUT}
        except GrokWebError as e:
            if xoa:
                raise GrokWebError(f"{e} (đã xoá {xoa} file trước khi lỗi).") from None
            raise
        except Exception as e:
            try:
                _close_session()
            except Exception:
                pass
            raise GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}); đã xoá {xoa} file.") from None
    finally:
        if cdp is not None and _session is not None:
            _session["used"] = time.time()
            _hien_cua_so(cdp, sid, False)               # cất cửa sổ ra ngoài màn hình như cũ
        _browser_lock.release()


# ---------------------------------------------------------------- đăng nhập bằng cửa sổ thường (dự phòng khi không có cookie)

def _set_login(state: str, message: str = "") -> None:
    with _login_lock:
        _login.update(state=state, message=message)


def _login_run() -> None:
    """Chạy ở luồng nền, giữ _browser_lock (do login_start lấy) tới khi xong."""
    proc = None
    da_dong_cua_so = False            # lỗi sau khi người dùng đã đóng cửa sổ là lỗi KIỂM TRA phiên, không phải lỗi mở cửa sổ
    try:
        _close_session()
        proc = chat_web._launch_plain(URL, profile=PROFILE)
        _set_login("waiting", f"Hãy vượt xác minh và đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        da_dong_cua_so = True
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        try:
            _open(cdp, sid, that=True)
            ok, why = True, ""
        except GrokWebError as e:
            ok, why = False, str(e)
        _close_session()
        if not ok:
            _set_login("failed", f"Chưa thấy phiên đăng nhập {LABEL}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại. ({why})")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _xac_minh.xong(dang_nhap_lai=True)
        _set_last(True)               # trang đã vào được: bỏ "Lần gần nhất lỗi" cũ (xác minh Cloudflare vừa qua, phiên hết hạn...)
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra để xem trang có nhận ảnh không.")
    except (GrokWebError, chat_web.WebChatError) as e:
        _set_login("failed", str(e))
    except Exception as e:
        _set_login("failed", chat_web.loi_dang_nhap(e, da_dong_cua_so))
    finally:
        if proc is not None and proc.poll() is None:
            try:
                chat_web._shutdown(proc, None)
            except Exception:
                pass
        _browser_lock.release()


def login_start() -> dict:
    if not dieu_khien_trinh_duyet.tim_trinh_duyet():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _login_lock:
        waiting = _login["state"] == "waiting"
    if waiting:
        return status()
    if not _browser_lock.acquire(blocking=False):
        raise HTTPException(409, f"Đang dùng {LABEL}, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
