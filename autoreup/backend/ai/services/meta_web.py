"""Meta AI (meta.ai) qua một cửa sổ Edge/Chrome THẬT, cùng cách làm với `webchat.py` (DeepSeek) và `geminiweb.py`.

Mục đích: thử dùng Meta AI để phân tích video (gửi mp4, lấy lại chữ gốc), xem có nhanh hơn đọc chữ trên hình (`ocr.py`) hay
nhận dạng giọng nói tại máy không. Hiện module CHỈ có phần nền: hồ sơ trình duyệt riêng `data/login/meta-web/` (không đụng hồ
sơ Edge/Chrome của người dùng, không commit), đăng nhập một lần bằng cửa sổ thường không có cổng gỡ lỗi (nên dùng TÀI KHOẢN
PHỤ), và kiểm tra phiên. Chưa nối vào quy trình nào cho tới khi đo xong tốc độ và độ chính xác.

Token/cookie nằm trong hồ sơ trình duyệt, không bao giờ ra khỏi nó: ta chỉ hỏi trang "đã đăng nhập chưa" (đúng/sai). Không
giả User-Agent hay che dấu hiệu tự động hoá. Giao diện trang đổi thì chỉnh bằng biến môi trường META_INPUT_SELECTOR (ô nhập);
WEBCHAT_SHOW=1 để hiện cửa sổ khi gỡ lỗi.
Đã đo (16/10/2026, chưa đăng nhập): meta.ai bắt buộc đăng nhập mới hỏi được ("Đăng nhập để bắt đầu"); có nút "Thêm file đính kèm".
"""

import atexit
import base64
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import threading
import time
import unicodedata
from urllib.parse import urlparse

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.ai.services import chat_web, gemini_web
from backend.database.luu_tru import doc_json, ghi_json
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "Meta AI"
URL = "https://www.meta.ai/"
CONFIG_FILE = THU_MUC_DU_LIEU / "metaweb.json"
PROFILE = chat_web.PROFILE_ROOT / "meta-web"
INPUT_SELECTOR = os.environ.get("META_INPUT_SELECTOR") or 'textarea, [contenteditable="true"], [role="textbox"]'

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
QUEUE_TIMEOUT = 900
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False


class MetaWebError(RuntimeError):
    """Lỗi dùng Meta AI web; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


class MetaLoiPhiaMeta(MetaWebError):
    """Meta AI tự báo lỗi thay cho câu trả lời ("Đã xảy ra lỗi. Vui lòng thử lại.", lỗi AI web #98): lỗi phía máy chủ Meta, sửa code không giúp được.
    Thông báo có "lỗi phía máy chủ" nên bảng lỗi AI web không ghi (`loi_ai_web._BO_QUA_CAU`), như Qwen quá tải."""


class MetaKhongPhanHoi(MetaWebError):
    """Meta AI nhận tin (đoạn chat có tin vừa gửi) mà KHÔNG trả lời gì, kể cả sau khi tải lại đoạn chat (lỗi AI web #121, 04/12/2026: tạo ảnh bìa, chờ đủ 240 giây
    "nút Dừng hết, ảnh: không"). Lượt sau ở đoạn chat MỚI thường được nên `generate_cover` thử lại như `MetaLoiPhiaMeta`; khác nó ở chỗ VẪN ghi bảng lỗi AI web
    (có thể lại là lỗi của code, như #74 đến #80 bấm Gửi quá sớm)."""


THONG_BAO_TAB_DONG = (f"Cửa sổ {LABEL} bị đóng giữa chừng nên không còn tab để điều khiển. Hãy thử lại: AutoReup tự mở cửa sổ mới. "
                      "Cửa sổ AutoReup mở trong trình duyệt chung tự đóng khi rảnh, không cần đóng tay lúc nó đang chạy.")


def _loi_dieu_khien(e: Exception, khi: str = "") -> MetaWebError:
    """Lỗi lệnh DevTools bất ngờ thành MetaWebError tiếng Việt; đóng cửa sổ đang giữ (kết nối hay tab có thể đã hỏng, lần sau mở lại).
    Tab bị đóng giữa chừng (lỗi AI web #110, `chat_web.tab_da_dong`) thì nói rõ thay cho câu DevTools thô. Câu DevTools gốc vào dòng Chẩn đoán của
    bảng lỗi AI web (`chan_doan`), không vào thông báo. Gọi khi đang giữ `_browser_lock`."""
    try:
        _close_session()
    except Exception:
        pass
    if chat_web.tab_da_dong(e):
        err = MetaWebError(THONG_BAO_TAB_DONG)
    else:
        err = MetaWebError(f"Không điều khiển được trình duyệt{khi} ({type(e).__name__}: {str(e)[:80]}).")
    err.chan_doan = f"DevTools: {type(e).__name__}: {str(e)[:160]}"
    return err


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Meta AI web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Meta AI web")


def status() -> dict:
    cfg = _read_config()
    with _login_lock:
        login = {"state": _login["state"], "message": _login["message"]}
    return {
        "label": LABEL,
        "logged_in_at": str(cfg.get("logged_in_at") or ""),
        "browser": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None,
        "login": login,
        "last": dict(_last),
        "last_session_url": str(cfg.get("last_session_url") or ""),
    }


def da_dang_nhap() -> bool:
    """Đã từng đăng nhập Meta AI ở máy này (chỉ đọc cấu hình, không mở trình duyệt). Dùng để quyết định có thể chuyển sang Meta AI khi Gemini không tạo được ảnh;
    phiên có thể đã hết hạn thật, khi đó `generate_cover` báo lỗi rõ ràng."""
    return bool(_read_config().get("logged_in_at"))


def get_last_session_url() -> str:
    return str(_read_config().get("last_session_url") or "")


def set_last_session_url(url: str) -> None:
    _update_config(last_session_url=str(url or ""))


def clear_last_session_url() -> None:
    _update_config(last_session_url="")


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- điều khiển trang

# Trạng thái trang: có ô nhập không, trang còn đòi đăng nhập không (nút "Đăng nhập"/"Log in" và câu mời đăng nhập), các ô chọn
# file và nút đính kèm. Không đọc cookie/localStorage.
_STATE_SCRIPT = """(() => {
  const text = (document.body && document.body.innerText) || '';
  const btn = [...document.querySelectorAll('button, [role=button], a')].map((b) => (b.getAttribute('aria-label') || b.innerText || '').trim());
  const editors = [...document.querySelectorAll(__INPUT__)].filter((e) => e.offsetParent !== null);
  return JSON.stringify({
    host: location.hostname, path: location.pathname,
    input: editors.length > 0,
    login_cta: btn.some((t) => /^(đăng nhập|log in|login|sign in)$/i.test(t)) || /đăng nhập (hoặc đăng ký )?để|log in (or sign up )?to/i.test(text),
    files: [...document.querySelectorAll('input[type=file]')].map((i) => ({accept: i.accept, multiple: i.multiple})),
    attach: btn.some((t) => /đính kèm|attach|upload|tải lên/i.test(t)),
    // Trang lỗi mạng của meta.ai (đo thật 24/11/2026, 1 trong 5 lần mở liền: cả trang chỉ có "AsyncSocketException: Network error, type = Network error,
    // errno = 104 (Connection reset by peer)", không tiêu đề, không ô nhập). Chỉ xét trang NGẮN, không có ô nhập, để chữ trong đoạn chat không bị nhận nhầm.
    loi_mang: !editors.length && text.length < 600 && /AsyncSocketException|Network error|Connection reset|errno\\s*=\\s*\\d+/i.test(text) ? text.trim().slice(0, 160) : ''
  });
})()"""
MO_LAI_LOI_MANG = 2        # số lần tải lại khi meta.ai trả trang lỗi mạng (lỗi thoáng qua phía Meta) trước khi báo lỗi
# Trang đang hiện gì khi không thấy ô nhập (lỗi AI web #95): máy, đường dẫn, trạng thái tải, tiêu đề, số chữ (chữ của trang chỉ khi trang NGẮN: trang lỗi / trang
# xác minh, không phải đoạn chat), số ô nhập khớp bộ chọn, các nút đăng nhập / xác minh / thử lại / đồng ý đang hiện. Không lấy nhãn nút khác (có thể có tên tài khoản).
_CHAN_DOAN_TRANG = """(() => { const vis = (e) => !!(e.offsetParent || e.getClientRects().length);
  const t = ((document.body && document.body.innerText) || '').trim();
  const o = [...document.querySelectorAll(__INPUT__)];
  const nut = [...document.querySelectorAll('button, [role=button], a')].filter(vis).map((b) => (b.getAttribute('aria-label') || b.innerText || '').trim())
    .filter((x) => x && x.length <= 40 && /đăng nhập|log in|sign in|tiếp tục|continue|xác minh|verify|thử lại|retry|try again|đồng ý|chấp nhận|accept|agree/i.test(x)).slice(0, 6);
  return 'máy ' + location.hostname + ', đường dẫn ' + location.pathname.slice(0, 12) + ', trang ' + document.readyState
    + ', tiêu đề ' + JSON.stringify((document.title || '').slice(0, 40)) + ', chữ ' + t.length + ' ký tự' + (t.length < 400 ? ' ' + JSON.stringify(t.slice(0, 160)) : '')
    + ', ô nhập ' + o.filter(vis).length + '/' + o.length + ' đang hiện, nút ' + (nut.join(' ; ') || 'không'); })()"""


def _js(template: str) -> str:
    return template.replace("__INPUT__", json.dumps(INPUT_SELECTOR))


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def signed_in(st: dict) -> bool:
    """Đã đăng nhập: có ô nhập và trang không còn mời đăng nhập."""
    return bool(st.get("input")) and not st.get("login_cta")


def _close_session() -> None:
    """Đóng cửa sổ đang giữ (nếu có). Gọi khi đang giữ _browser_lock, hoặc lúc thoát tiến trình."""
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc; mở cửa sổ ngoài màn hình nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not chat_web._alive(_session)):
        _close_session()        # cửa sổ đã đóng, hoặc còn cửa sổ mà kết nối DevTools đã đứt: mở lại thay vì chờ lệnh hết hạn
    if _session is None:
        proc, cdp = chat_web._launch(size="1280,900", offscreen=True, profile=PROFILE)
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
        except Exception:
            chat_web._shutdown(proc, cdp)
            raise
        _session = {"proc": proc, "cdp": cdp, "sid": sid, "used": time.time()}
        if not _reaper_started:
            _reaper_started = True
            atexit.register(_close_session)
            threading.Thread(target=_reap_idle, daemon=True).start()
    return _session["cdp"], _session["sid"]


def _reap_idle() -> None:
    """Luồng nền: đóng cửa sổ khi rảnh quá IDLE_CLOSE giây, không chen vào lúc đang dùng (xem canh_phien_ranh)."""
    canh_phien_ranh(lambda: _session, lambda: IDLE_CLOSE, lambda: _browser_lock, lambda: _close_session())


def _la_doan_chat_meta(href: str) -> bool:
    """`href` là một đoạn chat của Meta AI (`https://www.meta.ai/prompt/<mã>`, cùng mẫu `RE_CHAT` của phần tạo ảnh): chỉ địa chỉ dạng này mới được nhớ
    làm đoạn chat của lần nghe video và mở lại. Trước 29/11/2026 code chỉ nhớ đường dẫn có "/c/" hoặc "/chat/" nên KHÔNG BAO GIỜ nhớ được (lỗi AI web #110)."""
    try:
        p = urlparse(str(href or ""))
    except Exception:
        return False
    return p.scheme == "https" and p.hostname in ("www.meta.ai", "meta.ai") and bool(RE_CHAT.match(p.path))


def _open_chat(cdp, sid, url: str | None = None, force_new: bool = False) -> dict:
    """Mở đoạn chat `url` của Meta AI, chờ ô nhập. Không có `url` (hoặc `force_new`) thì mở trang chủ: gửi tin ở đó là mở một đoạn chat MỚI.
    Trước 29/11/2026, không có `url` thì mở trang chủ rồi chờ 10 giây tìm liên kết "/c/" hoặc "/chat/" ở thanh bên để mở "đoạn chat gần nhất": đoạn chat
    Meta là `/prompt/<mã>` nên không bao giờ thấy (nút Kiểm tra mất ~10 giây vô ích), và đoạn chat mới nhất ở thanh bên có thể là đoạn chat dịch hay tạo ảnh."""
    target_url = url if url and not force_new else URL
    cdp.call("Page.navigate", {"url": target_url}, session=sid, timeout=PAGE_TIMEOUT)
    deadline, st, mo_lai = time.time() + READY_TIMEOUT, {}, 0
    while time.time() < deadline:
        st = _state(cdp, sid)
        if st.get("login_cta") or signed_in(st):
            break
        if st.get("loi_mang"):                                 # trang lỗi mạng của Meta: tải lại ngay thay vì chờ hết READY_TIMEOUT rồi báo nhầm "giao diện đã đổi"
            if mo_lai >= MO_LAI_LOI_MANG:
                raise MetaWebError(f"meta.ai trả trang lỗi mạng (“{st['loi_mang'][:120]}”) cả sau {MO_LAI_LOI_MANG} lần tải lại: lỗi phía Meta hoặc mạng, hãy thử lại sau.")
            mo_lai += 1
            cdp.call("Page.navigate", {"url": target_url}, session=sid, timeout=PAGE_TIMEOUT)
            deadline = time.time() + READY_TIMEOUT
        time.sleep(0.5)
    else:
        e = MetaWebError(
            f"Không thấy ô nhập của {LABEL}: giao diện trang có thể đã đổi (chỉnh META_INPUT_SELECTOR) hoặc trang đang "
            "đòi xác minh (đặt WEBCHAT_SHOW=1 rồi khởi động lại để hiện cửa sổ và xem)."
        )
        try:                                                   # lỗi AI web #95 (25/11/2026) không cho biết trang đang hiện gì: ghi vào dòng Chẩn đoán của bảng lỗi
            cd = chat_web._eval(cdp, sid, _js(_CHAN_DOAN_TRANG))
            if isinstance(cd, str) and cd:
                e.chan_doan = cd
        except Exception:
            pass
        raise e
    if not signed_in(st):
        raise MetaWebError(f"Chưa đăng nhập {LABEL} hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.")
    return st


@theo_doi("meta", "kiểm tra kết nối")
def check() -> dict:
    """Kiểm tra không gửi gì: mở trang, xác nhận đã đăng nhập và thấy ô nhập. Trả {ok, ms, files, attach}: danh sách ô chọn file
    (kiểu file nhận được) giúp biết Meta AI có nhận mp4 không."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    t0 = time.time()
    try:
        for lan in range(2):
            try:
                cdp, sid = _page()
                st = _open_chat(cdp, sid)
                break
            except MetaWebError:
                raise
            except Exception as e:
                if lan or not chat_web.tab_da_dong(e):
                    raise
                try:                                  # tab bị đóng giữa chừng (lỗi AI web #110): bỏ cửa sổ cũ, mở cửa sổ mới thử lại MỘT lần
                    _close_session()
                except Exception:
                    pass
        if _session is not None:
            _session["used"] = time.time()
    except MetaWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        err = _loi_dieu_khien(e)
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000), "files": st.get("files") or [], "attach": bool(st.get("attach"))}


# ---------------------------------------------------------------- đăng nhập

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
        _set_login("waiting", f"Hãy đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), "
                              "xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else
                       "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        da_dong_cua_so = True
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        try:
            _open_chat(cdp, sid)
            ok, why = True, ""
        except MetaWebError as e:
            ok, why = False, str(e)
        _close_session()
        if not ok:
            _set_login("failed", f"Chưa thấy phiên đăng nhập {LABEL}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. "
                                 f"Bấm nút để thử lại. ({why})")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _set_last(True)               # trang đã vào được sau khi đăng nhập lại: bỏ "Lần gần nhất lỗi" cũ (lỗi AI web #59)
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra để xem trang có nhận file video không.")
    except MetaWebError as e:
        _set_login("failed", str(e))
    except chat_web.WebChatError as e:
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
    if waiting:                         # status() cũng lấy _login_lock: gọi trong khối trên là tự khoá chết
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


# ---------------------------------------------------------------- nghe video (lời gốc)
# Đã đo (16/10/2026): gửi mp4 (tới 28 MB, 207 giây đã thử) rồi hỏi, Meta AI nghe tiếng và trả từng câu kèm mốc giây (lệch trung
# bình ~0,4 giây trên video thử có giờ thật), khoảng 0,35 lần thời lượng video. Trang có bước "đang nghe lại nội dung" nên có lúc
# chữ đứng yên vài giây khi chưa trả lời xong: chỉ coi là xong khi đã có dòng đúng định dạng và nút Gửi hiện lại.
UPLOAD_TIMEOUT = 300
FILE_INPUT_TIMEOUT = 20    # giây chờ `input[type=file]` xuất hiện sau khi trang đã có ô nhập (xem ask_video)
ANSWER_TIMEOUT = 900      # giây chờ câu trả lời (tối thiểu)
ANSWER_HE_SO = 0.5        # video dài thì chờ tối đa `do_dai` x hệ số này nếu lớn hơn mức tối thiểu (đã đo ~0,2 đến 0,35 lần thời lượng; 75 phút ~ 13 phút trả lời, sát 900 giây)
SETTLE = 3.0              # giây chữ đứng yên (cộng nút Gửi hiện lại) mới coi là xong
QUIET_FALLBACK = 20.0     # không thấy nút Gửi nhưng chữ đã có dòng và đứng yên chừng này giây thì cũng coi là xong
# `ask_video` khi Meta đã XONG (nút Gửi hiện lại, không còn nút Dừng) mà chưa có dòng lời nào (06/12/2026, lỗi AI web #122: chờ đủ 15 phút rồi mới sang Grok). Trước đây
# chỉ có hạn chờ chung `ANSWER_TIMEOUT`, nên Meta báo lỗi, từ chối bằng chữ hay lưu tin mà không trả lời đều tốn 15 phút. CHƯA đo trên meta.ai lúc Meta đang nghe video
# dài: ngưỡng để rộng, và chỉ áp dụng khi trang đang ở một đoạn chat (`_la_doan_chat_meta`) và có nút Gửi (đang viết / đang nghe thì có nút Dừng thay nút Gửi).
VIDEO_KHONG_PHAN_HOI = 120.0  # giây đoạn chat không có chữ nào sau lời nhờ: tải lại đoạn chat MỘT lần, lần hai thì báo "không phản hồi"
VIDEO_SAI_DINH_DANG = 60.0    # giây Meta đã trả lời xong bằng chữ mà không có dòng lời nào đúng định dạng: báo lỗi kèm đuôi câu trả lời
_DOAN_CHAT_JS = "JSON.stringify([...document.querySelectorAll('a[href*=\"/prompt/\"]')].map((a) => a.getAttribute('href')))"
# `giây | câu gốc`; cột thứ ba (bản dịch) chỉ nhận nếu Meta vẫn trả. Mốc nhận cả `13:28` / `1:05:12` (đổi ra giây ở `_so_giay`); mốc phút+giây DÍNH LIỀN (`1328`) thì
# không phân biệt được với số giây ở đây, `phu_de_meta.chuan_hoa_phut_giay` nhận ra theo cả câu trả lời.
LINE_RE = re.compile(r"^\s*\[?(\d+(?::\d{1,2}){0,2}(?:[.,]\d+)?)\s*s?\]?\s*\|\s*([^|]*?)\s*(?:\|\s*(.*?))?\s*$")


def _so_giay(s: str) -> float:
    """'12.5', '12,5', '13:28', '1:05:12.5' -> số giây."""
    v = 0.0
    for x in s.replace(",", ".").split(":"):
        v = v * 60 + float(x)
    return v
# Nút Gửi của thanh soạn tin. Đo thật 24/11/2026: `button[data-testid="composer-send-button"][aria-label="Gửi"]`, tắt khi ô trống; lúc Meta đang trả lời thì
# không còn nút Gửi mà có nút "Dừng". Tìm theo `data-testid` trước (không đổi theo ngôn ngữ giao diện), nhãn "Gửi"/"Send" là dự phòng; nút mang nhãn Dừng/Stop không tính.
_NUT_GUI = ("(() => { const ok = (x) => !!x && !/dừng|stop/i.test(x.getAttribute('aria-label') || ''); "
            "const t = document.querySelector('[data-testid=composer-send-button]'); if (ok(t)) return t; "
            "const b = [...document.querySelectorAll('button')].find((x) => ['Gửi', 'Send'].includes((x.getAttribute('aria-label') || '').trim())); "
            "return ok(b) ? b : null; })()")
_SEND_STATE = "(() => { const b = " + _NUT_GUI + "; return b ? JSON.stringify({disabled: b.disabled || b.getAttribute('aria-disabled') === 'true'}) : null; })()"
_SEND_CLICK = "(() => { const b = " + _NUT_GUI + "; if (!b) return false; b.click(); return true; })()"
# Số ký tự còn trong ô nhập đang hiện (-1: không thấy ô nào). Đo thật 21/11/2026: ô nhập là `contenteditable` (không có textarea hiện), gửi xong thì trống.
_O_NHAP_CON = """(() => { const vis = (e) => !!(e.offsetParent || e.getClientRects().length);
  const o = [...document.querySelectorAll(__INPUT__)].filter(vis).map((e) => ((e.value !== undefined ? e.value : e.innerText) || '').trim().length);
  return o.length ? Math.max(...o) : -1; })()"""
# Focus vào khung soạn ĐANG HIỆN. Đo thật 24/11/2026: trang có HAI ô `data-testid="composer-input"`: `textarea` ẨN (không bao giờ nhận chữ) và `div[contenteditable]`
# hiện; lúc trang mới tải, bản dựng sẵn của máy chủ lại hiện `textarea` trước khi khung soạn thật dựng xong. Code cũ gọi `document.querySelector('textarea').focus()`
# (trúng ô ẩn, không có tác dụng) và chỉ gõ được nhờ trang tự focus khung soạn.
_FOCUS_O_NHAP = """(() => { const vis = (e) => !!(e.offsetParent || e.getClientRects().length);
  const o = [...document.querySelectorAll(__INPUT__)].filter(vis);
  const e = o.find((x) => x.isContentEditable) || o[0] || document.querySelector('textarea');
  if (e) e.focus(); return !!e; })()"""
# Trạng thái thanh soạn tin để ghi vào chẩn đoán khi không gửi được (chỉ đường dẫn, số ký tự trong ô, mã và nhãn nút; không có nội dung trò chuyện).
_CHAN_DOAN_SOAN = """(() => { const vis = (e) => !!(e.offsetParent || e.getClientRects().length);
  const o = [...document.querySelectorAll(__INPUT__)].filter(vis).map((e) => (e.isContentEditable ? 'soạn' : e.tagName.toLowerCase()) + ':' + ((e.value !== undefined ? e.value : e.innerText) || '').length);
  const nut = [...document.querySelectorAll('button')].filter(vis).map((b) => ((b.getAttribute('data-testid') || '') + '|' + (b.getAttribute('aria-label') || '').slice(0, 24)) + (b.disabled ? '(tắt)' : ''))
    .filter((t) => /composer|gửi|send|dừng|stop/i.test(t));
  return 'đường dẫn ' + location.pathname.slice(0, 12) + ', trang ' + document.readyState + ', ô nhập ' + (o.join(' ') || 'không') + ', nút ' + (nut.join(' ; ') || 'không'); })()"""
GUI_CHO_BAT = 15.0         # giây chờ nút Gửi bật sau khi gõ lời nhờ (lời nhờ dài thì ô nhập xử lý lâu hơn 0,5 giây)
GUI_THU = 3                # số lần bấm Gửi mà lời nhờ vẫn nằm trong ô nhập thì báo lỗi
GUI_CHO_KHUNG = 20.0       # giây chờ thanh soạn tin dựng xong (có nút Gửi) trước khi gõ: trang mở xong là có ô nhập nhưng nút Gửi có thể chưa có (máy bận)
# Lỗi AI web #74 đến #80 (24/11/2026, ĐÃ ĐO THẬT bằng ảnh giả + đúng lời nhờ ảnh bìa): bấm Gửi chỉ 0,5 đến 0,8 giây sau khi gõ thì với lời nhờ từ vài trăm ký tự trở lên,
# meta.ai vẫn lưu tin (thanh bên mọc đoạn chat mới mang tên lời nhờ) nhưng KHÔNG chuyển sang đoạn chat và KHÔNG BAO GIỜ trả lời (mở lại sau nhiều giờ vẫn chỉ có tin
# vừa gửi). 108 và 147 ký tự thì 0,8 giây vẫn được; 339 ký tự hỏng ở 0,8 giây, được ở 5 giây; 4599 ký tự hỏng ở 0,8 và 2,5 giây, được ở 5 giây (tạo ảnh ~24 giây).
# Trên trang không có dấu hiệu nào cho biết khung soạn đã xử lý xong (nút Gửi bật ngay sau 0,07 giây, textarea ẩn luôn rỗng), nên chờ theo độ dài.
GUI_CHO_SAU_GO = float(os.environ.get("META_CHO_SAU_GO") or 5.0)
GUI_CHO_SAU_GO_TOI_DA = 15.0


def _cho_sau_go(prompt: str) -> float:
    """Giây chờ từ lúc gõ xong lời nhờ tới lúc bấm Gửi: `GUI_CHO_SAU_GO`, thêm 1 giây cho mỗi 1000 ký tự vượt quá 2000 (4600 ký tự ~7,6 giây), tối đa 15 giây."""
    return min(GUI_CHO_SAU_GO_TOI_DA, GUI_CHO_SAU_GO + max(0, len(prompt or "") - 2000) / 1000)


def _cho_khung_soan(cdp, sid) -> bool:
    """Chờ thanh soạn tin dựng xong (có nút Gửi, bật hay tắt đều được) tối đa `GUI_CHO_KHUNG` giây. Lỗi AI web #81 (24/11/2026): "Không bấm được nút Gửi" 3 lần
    liền lúc máy đang bận chạy quy trình, không tái hiện được khi máy rảnh; đo thấy trang vừa tải có ô nhập (textarea của bản dựng sẵn) trước khi có nút Gửi."""
    han = time.time() + GUI_CHO_KHUNG
    while True:
        if chat_web._eval(cdp, sid, _SEND_STATE) is not None:
            return True
        if time.time() >= han:
            return False
        time.sleep(0.5)


def _loi_khung_soan(cdp, sid, thong_bao: str) -> MetaWebError:
    """MetaWebError kèm chẩn đoán thanh soạn tin (thuộc tính `chan_doan`: vào dòng "Chẩn đoán" của bảng lỗi AI web, không vào thông báo nên lỗi trùng vẫn gộp một dòng)."""
    e = MetaWebError(thong_bao)
    try:
        cd = chat_web._eval(cdp, sid, _js(_CHAN_DOAN_SOAN))
        if isinstance(cd, str) and cd:
            e.chan_doan = cd
    except Exception:
        pass
    return e


def _go_loi_nho(cdp, sid, prompt: str) -> None:
    """Focus khung soạn đang hiện, gõ `prompt`, rồi chờ `_cho_sau_go` giây cho khung soạn xử lý xong (xem `GUI_CHO_SAU_GO`) trước khi người gọi bấm Gửi."""
    chat_web._eval(cdp, sid, _js(_FOCUS_O_NHAP))
    cdp.call("Input.insertText", {"text": prompt}, session=sid, timeout=30)
    time.sleep(_cho_sau_go(prompt))


def _gui_tin(cdp, sid, prompt: str) -> None:
    """Gõ `prompt` vào ô nhập, bấm Gửi khi nút đã BẬT, rồi xác nhận tin đã đi (ô nhập trống); chưa đi thì bấm lại.
    Lỗi AI web #60 (21/11/2026): lời nhờ dịch 6885 ký tự, code cũ bấm Gửi 0,5 giây sau khi gõ mà không xét nút đã bật chưa. Lời nhờ nằm lại trong ô
    nhập (đuôi chữ trang là lời nhờ rồi "Tức thì", thiếu chữ mờ "Hỏi Meta AI..." của ô trống), trang đứng yên và lượt bị báo nhầm là "sai định dạng".
    Lỗi #81 (24/11/2026): chờ thanh soạn tin dựng xong trước khi gõ, và chờ nút Gửi XUẤT HIỆN (không chỉ chờ nút hết tắt). Chưa gửi lần nào mà không có nút Gửi thì
    báo lỗi kèm chẩn đoán thanh soạn tin. Không đọc được ô nhập (giao diện đổi, trang giả trong test) thì coi như đã gửi, như trước.
    Lỗi #114 (01/12/2026): bấm `GUI_THU` lần không đi thì nhấn Enter thêm một lần, vẫn không đi thì lỗi kèm chẩn đoán thanh soạn tin."""
    if not _cho_khung_soan(cdp, sid):
        raise _loi_khung_soan(cdp, sid, f"Không thấy nút Gửi của {LABEL} sau {int(GUI_CHO_KHUNG)} giây: trang chưa dựng xong khung soạn tin hoặc giao diện đã đổi.")
    _go_loi_nho(cdp, sid, prompt)
    han = time.time() + GUI_CHO_BAT
    for lan in range(GUI_THU):
        while time.time() < han:
            st = chat_web._eval(cdp, sid, _SEND_STATE)
            if st is None and lan:
                return                                       # nút Gửi đã thành nút Dừng sau lần bấm trước: tin đã đi
            try:
                tat = st is None or json.loads(st).get("disabled") is True
            except (TypeError, ValueError):
                tat = False
            if not tat:
                break
            time.sleep(0.5)
        if chat_web._eval(cdp, sid, _SEND_CLICK) is not True:
            if lan:
                return                                       # nút Gửi đã biến mất sau lần bấm trước (thành nút Dừng): tin đã đi
            raise _loi_khung_soan(cdp, sid, "Không bấm được nút Gửi của Meta AI.")
        time.sleep(1.0)
        con = chat_web._eval(cdp, sid, _js(_O_NHAP_CON))
        if not isinstance(con, (int, float)) or con < max(30, len(prompt) // 2):
            return
        han = max(han, time.time() + 3)
    # Lỗi AI web #114 (01/12/2026, gắn nhãn cảm xúc, 2467 ký tự): bấm Gửi 3 lần mà lời nhờ vẫn nằm trong ô nhập, và bảng lỗi không cho biết nút Gửi lúc đó bật
    # hay tắt (đo lại 04/12/2026: thanh soạn tin vẫn `composer-send-button` như cũ). Thử thêm MỘT lần bằng phím Enter thật như người gõ rồi mới báo lỗi, lỗi mang
    # chẩn đoán thanh soạn tin. CHƯA đo trên trang thật là Enter có gửi được khi bấm nút không đi hay không.
    if chat_web._eval(cdp, sid, _SEND_STATE) is None:
        return                                               # nút Gửi vừa thành nút Dừng: tin đã đi
    chat_web._eval(cdp, sid, _js(_FOCUS_O_NHAP))
    chat_web._press_enter(cdp, sid)
    time.sleep(1.0)
    con = chat_web._eval(cdp, sid, _js(_O_NHAP_CON))
    if not isinstance(con, (int, float)) or con < max(30, len(prompt) // 2):
        return
    raise _loi_khung_soan(cdp, sid, f"{LABEL} không nhận tin: đã bấm nút Gửi {GUI_THU} lần và nhấn Enter mà lời nhờ ({len(prompt)} ký tự) vẫn nằm trong ô nhập "
                                    "(giao diện có thể đã đổi).")


def prompt_for(lang: str | None) -> str:
    where = {"zh": "simplified Chinese", "en": "English", "ja": "Japanese", "ko": "Korean"}.get((lang or "").split("-")[0], "the original language")
    # CHỈ chép lời, KHÔNG dịch (14/11/2026): bước dịch của quy trình (ChatGPT / DeepSeek) lo; "nghe kèm dịch" cũ đã bỏ.
    # 16/11/2026: Meta từng ghi mốc phút+giây dính liền (1328 = 13:28) và gộp cả chục câu vào một dòng; nói rõ hai điều đó (mã vẫn tự sửa nếu Meta không nghe).
    return (f"Transcribe everything that is spoken in this video in {where}, exactly as heard. Do NOT translate. Output ONLY lines in "
            "this exact format, one per spoken sentence, no other text: start_seconds | original sentence\n"
            "start_seconds is when the sentence starts, as a plain number of seconds from the very start of the video, with one decimal (for example 4.3). "
            "Do NOT write minutes: 13 minutes 28 seconds is 808.0, not 1328 and not 13:28. Never put several sentences on one line.")


def _loi_node_cu(e: Exception) -> bool:
    """Lỗi DevTools do `nodeId` hết hiệu lực (trang vừa chuyển hướng hoặc dựng lại giữa hai lệnh DOM): đáng thử lại, không phải lỗi thật."""
    s = str(e).lower()
    return "could not find node" in s or "node with given id" in s or "no node" in s


# Trang đang hiện gì khi không thấy ô chọn file (lỗi AI web #116, 04/12/2026: bảng lỗi chỉ có câu "giao diện có thể đã đổi", trong khi đo lại cùng sáng đó
# thì ô chọn file có ngay 0,7 giây sau khi mở trang chủ). Thêm trạng thái hiển thị / focus của tab (cửa sổ AutoReup mở ở nền), số ô chọn file, nút đính kèm,
# hộp thoại đang mở. Không lấy chữ hay nhãn nút khác.
_CHAN_DOAN_O_FILE = """(() => { const vis = (e) => !!(e.offsetParent || e.getClientRects().length);
  return 'hiển thị ' + document.visibilityState + (document.hasFocus() ? '' : ' (không focus)') + ', ô chọn file ' + document.querySelectorAll('input[type=file]').length
    + ', nút đính kèm ' + ([...document.querySelectorAll('[data-testid=composer-add-attachment-button]')].filter(vis).length ? 'có' : 'không')
    + ', hộp thoại ' + [...document.querySelectorAll('[role=dialog], [role=alertdialog]')].filter(vis).length; })()"""


def _chan_doan_o_file(cdp, sid) -> str:
    """Một dòng mô tả trang (đường dẫn, tiêu đề, ô nhập, nút đăng nhập / xác minh) cộng phần riêng của ô chọn file. Đọc hỏng thì trả chuỗi rỗng."""
    phan = []
    for kb in (_js(_CHAN_DOAN_TRANG), _CHAN_DOAN_O_FILE):
        try:
            cd = chat_web._eval(cdp, sid, kb)
        except Exception:
            cd = None
        if isinstance(cd, str) and cd:
            phan.append(cd)
    return ", ".join(phan)


def _dat_file_vao_o_chon(cdp, sid, job: dict, duong_dan: list, cho: float | None = None) -> None:
    """Đặt file vào `input[type=file]` của trang, chờ tối đa `FILE_INPUT_TIMEOUT` giây. Hai điều đã gặp (đều làm hỏng cả nguồn Meta AI):
    (1) `input[type=file]` hiện SAU ô nhập khi trình duyệt còn "lạnh" (lượt đầu của một tiến trình, 14/11/2026), nên chờ nó xuất hiện thay vì hỏi đúng một lần;
    (2) trang vừa mở đoạn chat có thể chuyển hướng hoặc dựng lại giữa lệnh lấy `nodeId` và lệnh dùng nó, DevTools báo "Could not find node with given id" (14/11/2026, video 75 phút
    bị bỏ sang Grok vì đúng lỗi này sau 34 giây). Lỗi là RuntimeError nên `ask_video` coi như "huỷ" và ném thẳng lên; nay lấy `nodeId` và đặt file TRONG CÙNG vòng thử lại và coi lỗi
    nodeId cũ là "trang chưa ổn định". Huỷ thật (`_kiem_tra_huy`) và mọi RuntimeError khác vẫn bay thẳng ra. `cho`: giây chờ tối đa (mặc định `FILE_INPUT_TIMEOUT`).
    Lỗi AI web #84 (24/11/2026): `generate_cover` tự lấy `nodeId` rồi đặt file ở hai lệnh rời, không thử lại, nên gặp đúng lỗi (2) ("Could not find node with given id",
    báo "Không điều khiển được trình duyệt"); nay dùng chung hàm này.
    Lỗi AI web #116 (04/12/2026, tạo ảnh bìa lúc 00:57): 20 giây không thấy ô chọn file, nhưng đo lại sáng cùng ngày thì giao diện KHÔNG đổi (ô chọn file có sau
    0,7 giây). Nay hết `cho` giây thì tải lại trang MỘT lần rồi chờ thêm `cho` giây nữa; vẫn không thấy thì lỗi mang chẩn đoán của trang lúc trước và sau khi tải lại
    (`_chan_doan_o_file`) để lần sau biết trang hiện gì."""
    from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy
    cho = FILE_INPUT_TIMEOUT if cho is None else cho
    han, loi_cu, cd_truoc = time.time() + cho, None, None
    while True:
        _kiem_tra_huy(job)
        try:
            doc = cdp.call("DOM.getDocument", {"depth": 1}, session=sid)
            node = cdp.call("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"}, session=sid).get("nodeId")
            if node:
                cdp.call("DOM.setFileInputFiles", {"files": duong_dan, "nodeId": node}, session=sid)
                return
        except RuntimeError as e:
            if not _loi_node_cu(e):
                raise
            loi_cu = e
        if time.time() >= han:
            if cd_truoc is None:                                 # lần đầu hết giờ: ghi lại trang đang hiện, tải lại một lần rồi chờ thêm
                cd_truoc = _chan_doan_o_file(cdp, sid)
                cdp.call("Page.reload", {}, session=sid, timeout=PAGE_TIMEOUT)
                han = time.time() + cho
                continue
            e = MetaWebError("Không thấy ô chọn file của Meta AI (đã tải lại trang một lần): giao diện trang có thể đã đổi"
                             + (f" hoặc trang cứ dựng lại ({str(loi_cu)[:60]})." if loi_cu else "."))
            e.chan_doan = f"trước khi tải lại: {cd_truoc or 'không đọc được'}; sau khi tải lại: {_chan_doan_o_file(cdp, sid) or 'không đọc được'}"
            raise e
        time.sleep(0.5)


def prompt_tiep(khoang: list, lang: str | None) -> str:
    """Lời nhờ Meta AI VIẾT TIẾP trong đúng đoạn chat vừa nghe video (`do_phu_loi`: lời chép chưa phủ hết tiếng nói). `khoang` = [(từ giây, tới giây)] các khoảng còn thiếu.
    Không có dòng nào của lời nhờ này bắt đầu bằng số rồi dấu `|`, để `parse_lines` không nhận nhầm lời nhờ bị trang lặp lại là một dòng lời thoại."""
    where = {"zh": "simplified Chinese", "en": "English", "ja": "Japanese", "ko": "Korean"}.get((lang or "").split("-")[0], "the original language")
    ds = ", ".join(f"{a:.0f}s to {b:.0f}s" for a, b in khoang[:6])
    return (f"Your transcript of this video is incomplete: speech is still missing in these ranges, counted in seconds from the very start of the video: {ds}. "
            f"Continue the transcript now in {where}, exactly as heard, do NOT translate and do NOT repeat sentences you already wrote. Output ONLY the missing lines, one per spoken "
            "sentence, in the same format as before: start_seconds | original sentence (start_seconds is a plain number of seconds counted from the very start of the video, "
            "one decimal, never minutes). "
            "If a range has no speech at all (only music or silence), output ONE line for it: start_seconds | (âm nhạc).")


def parse_lines(text: str) -> list:
    """[(giây bắt đầu, câu gốc, bản dịch hoặc "")] từ câu trả lời, bỏ dòng không đúng định dạng, sắp theo giờ."""
    out = []
    for ln in (text or "").splitlines():
        m = LINE_RE.match(ln)
        if m and m.group(2):
            try:
                out.append((_so_giay(m.group(1)), m.group(2), m.group(3) or ""))
            except ValueError:
                continue
    return sorted(out, key=lambda x: x[0])


def to_cues(lines: list, total: float | None = None, max_dur: float = 8.0) -> list:
    """[bắt đầu, độ dài, chữ gốc]: độ dài = tới câu sau (tối đa max_dur giây), câu cuối tới hết video hoặc 4 giây."""
    cues = []
    for i, (start, zh, _vi) in enumerate(lines):
        nxt = lines[i + 1][0] if i + 1 < len(lines) else (total if total and total > start else start + 4.0)
        cues.append([round(start, 3), round(max(0.6, min(max_dur, nxt - start)), 3), zh])
    return cues


def _doan_chat_thanh_ben(cdp, sid) -> list:
    """Đường dẫn các đoạn chat ở thanh bên (đầu danh sách = mới nhất); trang không trả được danh sách thì []."""
    try:
        ds = json.loads(chat_web._eval(cdp, sid, _DOAN_CHAT_JS) or "[]")
    except (TypeError, ValueError):
        return []
    return [str(h) for h in ds if h] if isinstance(ds, list) else []


def _chan_doan_video(cdp, sid, text: str, prompt: str) -> str:
    """Trang lúc `ask_video` hết giờ (thuộc tính `chan_doan` của lỗi, vào dòng "Chẩn đoán" của bảng lỗi AI web): đường dẫn, còn nút Dừng không, số dòng đúng
    định dạng, độ dài và đuôi phần trả lời. Lỗi #122 (06/12/2026) chỉ có "không trả lời xong sau 15 phút", không biết Meta đã làm gì."""
    try:
        duong_dan = str(chat_web._eval(cdp, sid, "location.pathname") or "")
        gui = chat_web._eval(cdp, sid, _SEND_STATE)
    except Exception:
        duong_dan, gui = "", None
    gon = _chu_tra_loi(text, prompt)
    return (f"đường dẫn {duong_dan[:12] or '?'}, {'có nút Gửi (Meta coi là đã xong)' if gui is not None else 'không thấy nút Gửi (còn nút Dừng?)'}, "
            f"{len(parse_lines(text))} dòng đúng định dạng, phần trả lời {len(gon)} ký tự, đuôi: {gon[-80:]!r}")


@theo_doi("meta", "hỏi kèm video")
def ask_video(path: str, prompt: str, job: dict, force_new: bool = False, do_dai: float | None = None) -> str:
    """Gửi một file mp4 và câu lệnh cho Meta AI, trả chữ của phần trả lời. MỖI VIDEO MỘT ĐOẠN CHAT MỚI: câu trả lời được đọc từ chữ của CẢ trang, nên gửi
    vào đoạn chat của video trước thì dòng lời của video trước lẫn vào (29/11/2026: trước đây code định dùng lại đoạn chat cũ nhưng không bao giờ nhớ được
    địa chỉ, nên thực tế lần nào cũng là chat mới; nay làm rõ). Đoạn chat vừa dùng được nhớ (`last_session_url`) CHỈ để `hoi_tiep` mở lại khi viết tiếp.
    `force_new` giữ cho tương thích (luôn mở chat mới). `do_dai` (giây, thời lượng video) kéo dài hạn chờ câu trả lời cho video dài (`ANSWER_HE_SO`).
    Không chờ hết hạn khi chắc Meta đã thôi (06/12/2026, lỗi #122): trang không tự sang đoạn chat mới thì tự mở nó; đã xong (có nút Gửi) mà báo lỗi thì
    `MetaLoiPhiaMeta` ngay, trả lời chữ sai định dạng thì lỗi sau `VIDEO_SAI_DINH_DANG`, không có chữ nào thì tải lại một lần rồi `MetaKhongPhanHoi`."""
    han_tra_loi = max(ANSWER_TIMEOUT, int((do_dai or 0) * ANSWER_HE_SO))
    from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")

    try:
        clear_last_session_url()                                      # đoạn chat của video trước không còn là chỗ để viết tiếp
        cdp, sid = _page()
        _open_chat(cdp, sid, force_new=True)
        job["stage"] = "Đang gửi video cho Meta AI..."
        cdp.call("DOM.enable", session=sid)
        _dat_file_vao_o_chon(cdp, sid, job, [path])
        t0 = time.time()
        while time.time() - t0 < UPLOAD_TIMEOUT:                       # nút Gửi chỉ bật khi video đã tải xong
            _kiem_tra_huy(job)
            s = chat_web._eval(cdp, sid, _SEND_STATE)
            if s and not json.loads(s).get("disabled"):
                break
            time.sleep(0.25)
        else:
            raise MetaWebError("Meta AI chưa nhận xong file video (quá lớn hoặc bị từ chối).")
        truoc_chat = _doan_chat_thanh_ben(cdp, sid)                    # đoạn chat đã có TRƯỚC khi gửi: đoạn mới xuất hiện sau đó là của lượt này
        _go_loi_nho(cdp, sid, prompt)                                  # gõ rồi chờ khung soạn xử lý xong (lỗi #74 đến #80: bấm Gửi sớm thì Meta không trả lời)
        if chat_web._eval(cdp, sid, _SEND_CLICK) is not True:
            raise _loi_khung_soan(cdp, sid, "Không bấm được nút Gửi của Meta AI.")
        job["stage"] = "Meta AI đang nghe video..."
        time.sleep(1.5)
        echo = chat_web._eval(cdp, sid, "document.body.innerText") or ""
        t_send, last, changed = time.time(), echo, time.time()
        da_mo = tai_lai = False
        while time.time() - t_send < han_tra_loi:
            _kiem_tra_huy(job)
            time.sleep(0.5)
            cur = chat_web._eval(cdp, sid, "document.body.innerText") or ""
            now = time.time()
            if cur != last:
                last, changed = cur, now
                job["percent"] = min(90.0, 10.0 + (now - t_send) / 3)
                continue
            if not parse_lines(cur):                                  # chưa có dòng nào đúng định dạng: thường là còn đang nghe
                if now - changed < SETTLE:
                    continue
                href = str(chat_web._eval(cdp, sid, "location.href") or "")
                if not _la_doan_chat_meta(href):
                    # Meta đôi khi KHÔNG tự chuyển sang đoạn chat mới (như `generate_cover`, `MO_CHAT_SAU`): câu trả lời được viết ở đó mà trang này không bao giờ thấy.
                    moi = [h for h in _doan_chat_thanh_ben(cdp, sid) if RE_CHAT.match(h) and h not in truoc_chat] if href and not da_mo and now - t_send >= MO_CHAT_SAU else []
                    if moi:
                        da_mo = True
                        cdp.call("Page.navigate", {"url": URL.rstrip("/") + moi[0]}, session=sid, timeout=PAGE_TIMEOUT)
                        last, changed = "", time.time()
                    continue
                if chat_web._eval(cdp, sid, _SEND_STATE) is None:
                    continue                                          # còn nút Dừng: Meta đang nghe / đang viết
                gon, yen = _chu_tra_loi(cur, prompt, chac=tai_lai or da_mo), now - changed
                if gon and _meta_bao_loi(gon):
                    raise MetaLoiPhiaMeta(f"{LABEL} báo lỗi thay vì chép lời video: “{gon}” (lỗi phía máy chủ Meta).")
                if gon and yen >= VIDEO_SAI_DINH_DANG:
                    raise MetaWebError(f"{LABEL} trả lời xong mà không có dòng lời nào đúng định dạng: “{gon[-220:]}”")
                if not gon and yen >= VIDEO_KHONG_PHAN_HOI:
                    if not tai_lai:                                   # trang có thể không tự cập nhật: tải lại đúng đoạn chat này MỘT lần
                        tai_lai = True
                        cdp.call("Page.navigate", {"url": href}, session=sid, timeout=PAGE_TIMEOUT)
                        last, changed = "", time.time()
                        continue
                    raise MetaKhongPhanHoi(f"{LABEL} không phản hồi: đoạn chat chỉ có video và lời nhờ vừa gửi, đứng yên {int(yen)} giây kể cả sau khi tải lại.")
                continue
            send_back = chat_web._eval(cdp, sid, _SEND_STATE) is not None
            if (send_back and now - changed >= SETTLE) or now - changed >= QUIET_FALLBACK:
                _set_last(True)
                if _session is not None:
                    _session["used"] = time.time()
                cur_url = str(chat_web._eval(cdp, sid, "location.href") or "")
                if _la_doan_chat_meta(cur_url):
                    set_last_session_url(cur_url)
                return cur
        e = MetaWebError(f"Meta AI không trả lời xong sau {max(1, han_tra_loi // 60)} phút.")
        e.chan_doan = _chan_doan_video(cdp, sid, last, prompt)
        raise e
    except MetaWebError as e:                                         # PHẢI đứng trước `except RuntimeError` (MetaWebError là RuntimeError)
        _set_last(False, str(e))
        raise
    except RuntimeError as e:
        if not chat_web.tab_da_dong(e):
            raise                                                     # huỷ ("Đã huỷ") đi thẳng lên tác vụ
        err = _loi_dieu_khien(e)                                      # lỗi DevTools cũng là RuntimeError: tab bị đóng giữa chừng thì báo rõ (lỗi AI web #110)
        _set_last(False, str(err))
        raise err from None
    except Exception as e:
        err = _loi_dieu_khien(e)
        _set_last(False, str(err))
        raise err from None
    finally:
        try:
            _browser_lock.release()
        except RuntimeError:
            pass


def _la_trang_chat(href: str) -> bool:
    """Địa chỉ là một đoạn chat cụ thể (đường dẫn khác "/"), không phải trang chủ trống."""
    try:
        return urlparse(href).path not in ("", "/")
    except Exception:
        return False


def _thay_tin_gui(text: str, prompt: str) -> bool:
    """Trang có hiện tin vừa gửi không (tìm dòng đầu của lời nhờ, như `_phan_moi`; tin dài bị Meta thu gọn vẫn hiện dòng đầu)."""
    dong_dau = next((x.strip() for x in prompt.splitlines() if x.strip()), "")[:40]
    return bool(dong_dau) and dong_dau in (text or "")


def _phan_moi(truoc: str, sau: str, prompt: str, chac: bool = False) -> str:
    """Phần chữ MỚI của trang sau khi gửi `prompt`: nếu trang chỉ nối thêm thì phần nối thêm, không thì phần sau lời nhờ (tìm theo dòng đầu), không tìm được thì cả trang
    (người gọi lọc dòng trùng nên lấy dư không hại). Rồi bỏ tin vừa gửi mà trang hiện lại: chỉ giữ phần sau ĐUÔI lời nhờ, để bảng lỗi AI web trích đúng câu trả
    lời (lỗi #60 chỉ trích được chính lời nhờ). Đuôi là 40 ký tự cuối của dòng cuối (ở lời nhờ dịch đó là cuối mảng câu nguồn, riêng cho từng lô); tin dài bị
    Meta thu gọn (nút "Mở rộng tin nhắn", đã gặp 21/11/2026: trang chỉ hiện tới hết lời dặn, không hiện mảng câu nguồn) thì lần lượt thử đuôi các dòng trước.
    `chac`: trang vừa tải lại, không so được với chữ cũ: chỉ nhận đuôi của dòng CUỐI (riêng cho lời nhờ này), không thấy thì trả "" thay vì cả trang, kẻo nhận
    nhầm câu trả lời của lô trước trong cùng đoạn chat (các dòng lời dặn giống hệt nhau giữa các lô)."""
    if truoc and sau.startswith(truoc):
        phan = sau[len(truoc):]
    else:
        dong_dau = next((x.strip() for x in prompt.splitlines() if x.strip()), "")[:40]
        i = sau.rfind(dong_dau) if dong_dau else -1
        phan = sau[i + len(dong_dau):] if i >= 0 else sau
    dong = [x.strip() for x in reversed(prompt.splitlines()) if x.strip()]
    thu = dong[:1] if chac else ([d for d in dong if len(d) >= 20] or dong[:1])     # dòng quá ngắn dễ trùng chữ trong câu trả lời
    for duoi in [d[-40:] for d in thu]:
        j = phan.rfind(duoi)
        if j >= 0:
            return phan[j + len(duoi):]
    return "" if chac else phan


@theo_doi("meta", "viết tiếp lời")
def hoi_tiep(prompt: str, job: dict, do_dai: float | None = None, nhan: str | None = None) -> str:
    """Gửi MỘT tin chữ (không kèm file) vào đoạn chat ĐANG MỞ của lần `ask_video` vừa xong, rồi trả phần chữ mới của câu trả lời (người dùng 14/11/2026: lời chép thiếu thì "gọi ngay
    đoạn chat đó để tiếp tục"). Trình duyệt còn giữ trang sau lần nghe (`IDLE_CLOSE`); trang không còn ở một đoạn chat thì mở lại đoạn chat gần nhất đã nhớ, không có thì báo lỗi (KHÔNG mở chat mới
    vì chat mới không còn video để viết tiếp). Câu trả lời không có dòng lời thoại nào cũng là kết quả hợp lệ (AI không có gì để thêm): trả phần chữ đó.
    `nhan`: chữ tiến độ trong lúc chờ trả lời khi tin này KHÔNG phải nhờ viết tiếp (lời theo mốc gửi lô kế tiếp: "Meta AI đang điền chữ theo mốc: lô 3/8"); bỏ trống thì
    ghi "đang viết tiếp phần lời còn thiếu" như trước."""
    from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy
    han_tra_loi = max(ANSWER_TIMEOUT, int((do_dai or 0) * ANSWER_HE_SO))
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        url = get_last_session_url()
        nho = url if _la_doan_chat_meta(url) else ""
        hien_tai = str(chat_web._eval(cdp, sid, "location.href") or "")
        if nho and urlparse(hien_tai).path != urlparse(nho).path:
            # Trang đang ở chỗ khác (trang chủ, đoạn chat dịch hay tạo ảnh của lượt chen giữa): mở lại ĐÚNG đoạn chat của lần nghe; mở không được
            # (đoạn chat đã bị dọn) thì báo lỗi, KHÔNG gửi vào trang đang hiện vì ở đó không có video để viết tiếp.
            _open_chat(cdp, sid, url=nho)
            if urlparse(str(chat_web._eval(cdp, sid, "location.href") or "")).path != urlparse(nho).path:
                clear_last_session_url()
                raise MetaWebError(f"{LABEL} không mở lại được đoạn chat của lần nghe trước (có thể đã bị dọn) để viết tiếp.")
        elif not nho and not _la_trang_chat(hien_tai):
            raise MetaWebError(f"{LABEL} không còn đoạn chat của lần nghe trước để viết tiếp.")
        truoc = chat_web._eval(cdp, sid, "document.body.innerText") or ""
        _gui_tin(cdp, sid, prompt)
        job["stage"] = nhan or "Meta AI đang viết tiếp phần lời còn thiếu..."
        time.sleep(1.5)
        echo = chat_web._eval(cdp, sid, "document.body.innerText") or ""
        t_send, last, changed, da_tra_loi = time.time(), echo, time.time(), False
        while time.time() - t_send < han_tra_loi:
            _kiem_tra_huy(job)
            time.sleep(0.5)
            cur = chat_web._eval(cdp, sid, "document.body.innerText") or ""
            now = time.time()
            if cur != last:
                last, changed, da_tra_loi = cur, now, True
                continue
            if not da_tra_loi:
                continue                                              # trang chưa đổi gì sau lời nhờ: chưa bắt đầu trả lời
            send_back = chat_web._eval(cdp, sid, _SEND_STATE) is not None
            if (send_back and now - changed >= SETTLE) or now - changed >= QUIET_FALLBACK:
                if _session is not None:
                    _session["used"] = time.time()
                return _phan_moi(truoc, cur, prompt)
        raise MetaWebError(f"Meta AI không trả lời phần viết tiếp sau {max(1, han_tra_loi // 60)} phút.")
    except RuntimeError as e:
        if not chat_web.tab_da_dong(e):
            raise
        raise _loi_dieu_khien(e, " khi viết tiếp") from None          # tab bị đóng giữa chừng (lỗi AI web #110)
    except Exception as e:
        raise _loi_dieu_khien(e, " khi viết tiếp") from None
    finally:
        try:
            _browser_lock.release()
        except RuntimeError:
            pass


# ---------------------------------------------------------------- hỏi bằng CHỮ: AI dịch dự phòng (20/11/2026)
# Người dùng (20/11/2026): dịch theo thứ tự ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen, AI đứng trước lỗi thì chuyển AI sau (xem `dich.trinh_web_san_sang`).
# Dịch dùng một đoạn chat RIÊNG (`cuoc_dich` trong cấu hình), không chen vào đoạn chat của lần nghe video; và vì `hoi_tiep` gửi vào đoạn chat ĐANG MỞ trên trang,
# dịch xong thì trả trang về đúng chỗ cũ (đoạn chat đang mở, hoặc trang chủ để `hoi_tiep` tự mở lại đoạn chat đã nhớ).
CHU_TRA_LOI = 300          # giây chờ câu trả lời mặc định
CHU_SAI_DINH_DANG = 60     # trang đã trả lời (chữ đứng yên chừng này giây) mà `done` vẫn chưa nhận: bỏ, báo sai định dạng


def _loi_chu(phan: str, done, yen: int, dang_viet: bool, tai_lai: bool) -> str:
    """Câu báo lỗi khi chữ của trang đứng yên `yen` giây mà `done` chưa nhận. Tách ba trường hợp, trước đây đều là "sai định dạng": chưa viết gì, viết dở
    rồi đứng (trang vẫn coi là đang viết) và viết xong nhưng sai định dạng. Hai trường hợp đầu có chữ "không phản hồi" nên bảng lỗi AI web xếp vào loại câu trả lời."""
    tom = chat_web.tom_tat_tra_loi(phan, getattr(done, "can", None), getattr(done, "dem", None))
    sau = " kể cả sau khi tải lại đoạn chat" if tai_lai else ""
    gon = _bo_giao_dien(phan)
    if not gon:          # lỗi AI web #94: phần mới chỉ là "Hôm nay Hỏi Meta AI... Tức thì" (nhóm ngày ở thanh bên, ô nhập trống) từng bị báo "sai định dạng"
        if dang_viet:
            return f"{LABEL} không phản hồi: trang còn báo đang viết (nút Dừng) nhưng chưa có chữ nào, đứng yên {yen} giây{sau}."
        return f"{LABEL} không phản hồi: trang chỉ có tin vừa gửi, đứng yên {yen} giây{sau}."
    if _meta_bao_loi(gon):
        return f"{LABEL} báo lỗi thay cho câu trả lời: “{gon}” (lỗi phía máy chủ Meta)."
    if dang_viet:
        return f"{LABEL} viết dở rồi không phản hồi tiếp: chữ đứng yên {yen} giây{sau} ({tom})."
    return f"{LABEL} trả lời sai định dạng ({tom})."


def dich_bat() -> bool:
    """Công tắc "dùng Meta AI để dịch khi các AI đứng trước lỗi" (mặc định bật)."""
    return _read_config().get("dich") is not False


def set_dich(on: bool) -> dict:
    _update_config(dich=bool(on))
    return status()


@theo_doi("meta", "dịch")
def hoi_chu(prompt: str, done, timeout: float | None = None) -> str:
    """Gửi MỘT tin chữ vào đoạn chat dịch, chờ tới khi `done(phần chữ mới)` nhận và chữ đứng yên, rồi trả phần chữ MỚI của trang (có cả tin vừa gửi: người gọi
    chỉ đọc các dòng đúng định dạng). Lỗi là MetaWebError.
    Gửi ở trang chủ mà Meta không tự sang đoạn chat mới (lỗi #118) thì sau `MO_CHAT_SAU` tự mở đoạn chat mới ở thanh bên; không có thì báo "trang không hiện tin vừa gửi"."""
    han = int(timeout or CHU_TRA_LOI)
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    cdp = sid = None
    truoc_href = ""
    try:
        cdp, sid = _page()
        truoc_href = str(chat_web._eval(cdp, sid, "location.href") or "")
        cuoc = str(_read_config().get("cuoc_dich") or "")
        try:
            _open_chat(cdp, sid, url=cuoc) if cuoc else _open_chat(cdp, sid, force_new=True)
        except MetaWebError:
            if not cuoc:
                raise
            _update_config(cuoc_dich=None)                    # đoạn chat dịch cũ không mở được: dùng đoạn chat mới
            _open_chat(cdp, sid, force_new=True)
        truoc_chat = _doan_chat_thanh_ben(cdp, sid)                # đoạn chat đã có TRƯỚC khi gửi: đoạn mới xuất hiện sau đó là của lượt này
        truoc = chat_web._eval(cdp, sid, "document.body.innerText") or ""
        _gui_tin(cdp, sid, prompt)
        t_send, last, changed, da_doi, tai_lai = time.time(), truoc, time.time(), False, False
        o_chat = da_mo = chac = False
        while time.time() - t_send < han:
            time.sleep(0.5)
            cur = chat_web._eval(cdp, sid, "document.body.innerText") or ""
            now = time.time()
            if cur != last:
                last, changed, da_doi = cur, now, True
                continue
            if not o_chat and now - t_send >= MO_CHAT_SAU:
                # Lỗi AI web #118 (06/12/2026): gửi ở trang chủ (đoạn chat mới) mà Meta KHÔNG tự chuyển sang đoạn chat đó (như `ask_video`, `generate_cover`):
                # trang chỉ còn thanh bên + trang chủ, câu trả lời được viết ở đoạn chat mà trang này không thấy, và lượt bị báo nhầm "sai định dạng".
                o_chat = _la_doan_chat_meta(str(chat_web._eval(cdp, sid, "location.href") or ""))
                if not o_chat and not da_mo:
                    moi = [h for h in _doan_chat_thanh_ben(cdp, sid) if RE_CHAT.match(h) and h not in truoc_chat]
                    if moi:
                        da_mo = o_chat = chac = True
                        truoc = ""                                 # trang dựng lại từ đầu: chỉ nhận phần sau đuôi của chính lời nhờ này (`chac`)
                        cdp.call("Page.navigate", {"url": URL.rstrip("/") + moi[0]}, session=sid, timeout=PAGE_TIMEOUT)
                        last, changed, da_doi = "", time.time(), False
                        continue
            if not da_doi:
                continue
            phan, yen = _phan_moi(truoc, cur, prompt, chac=chac), now - changed
            xong_viet = chat_web._eval(cdp, sid, _SEND_STATE) is not None      # nút Gửi đã hiện lại (không còn nút Dừng): Meta coi là đã trả lời xong
            if done(phan) and ((xong_viet and yen >= SETTLE) or yen >= QUIET_FALLBACK):
                href = str(chat_web._eval(cdp, sid, "location.href") or "")
                if _la_trang_chat(href):
                    _update_config(cuoc_dich=href)
                if _session is not None:
                    _session["used"] = time.time()
                return phan
            # Đo thật 21/11/2026 (lỗi #60), cùng một lô 60 câu ~7400 ký tự gửi nhiều lần: phần lớn trả đủ 60/60 trong ~27 giây; có lần Meta "suy nghĩ" rồi kết
            # luận "chưa thấy nội dung đầu vào" và trả lời xong mà không có dòng nào (nút Gửi hiện lại), có lần chữ đứng yên sau vài chữ đầu. Meta đã xong mà
            # sai thì báo sau QUIET_FALLBACK giây (trước đây luôn chờ đủ 60 giây) để chuỗi dịch thử lại / sang AI kế sớm; trang còn coi là đang viết mà chữ
            # đứng yên thì tải lại đoạn chat MỘT lần để đọc câu trả lời đã lưu trên máy chủ.
            if (xong_viet and yen >= QUIET_FALLBACK) or yen >= CHU_SAI_DINH_DANG:
                href = str(chat_web._eval(cdp, sid, "location.href") or "")
                khong_o_chat = not _la_doan_chat_meta(href) and not _thay_tin_gui(cur, prompt)
                if khong_o_chat and not da_mo and yen < CHU_SAI_DINH_DANG:
                    continue                                     # thanh bên có thể hiện đoạn chat mới chậm: chờ tới CHU_SAI_DINH_DANG rồi mới bỏ
                if not xong_viet and not tai_lai and _la_trang_chat(href):
                    tai_lai, chac, truoc = True, True, ""        # trang dựng lại từ đầu: chỉ nhận phần sau đuôi của chính lời nhờ này (`chac`)
                    _open_chat(cdp, sid, url=href)
                    last, changed = chat_web._eval(cdp, sid, "document.body.innerText") or "", time.time()
                    continue
                if khong_o_chat:
                    e = MetaWebError(f"{LABEL} không phản hồi: trang không hiện tin vừa gửi (vẫn ở {urlparse(href).path or '/'}, "
                                     f"{'đã mở đoạn chat mới ở thanh bên' if da_mo else 'không thấy đoạn chat mới ở thanh bên'}), đứng yên {int(yen)} giây.")
                    e.chan_doan = (f"đoạn chat ở thanh bên: {len(truoc_chat)} trước khi gửi, {len(_doan_chat_thanh_ben(cdp, sid))} lúc bỏ; "
                                   f"{'có nút Gửi' if xong_viet else 'không thấy nút Gửi (còn nút Dừng?)'}; trang {len(cur)} ký tự")
                    raise e
                raise MetaWebError(_loi_chu(phan, done, int(yen), not xong_viet, tai_lai))
        raise MetaWebError(f"{LABEL} không trả lời xong sau {han} giây.")
    except RuntimeError as e:
        if not chat_web.tab_da_dong(e):
            raise
        cdp = None                                               # tab bị đóng giữa chừng (lỗi AI web #110): không còn trang để trả về chỗ cũ
        raise _loi_dieu_khien(e) from None
    except Exception as e:
        cdp = None
        raise _loi_dieu_khien(e) from None
    finally:
        try:
            if cdp is not None:                                  # trả trang về chỗ cũ để `hoi_tiep` của lần nghe video không gửi nhầm vào đoạn chat dịch
                cdp.call("Page.navigate", {"url": truoc_href if _la_trang_chat(truoc_href) else URL}, session=sid, timeout=PAGE_TIMEOUT)
        except Exception:
            pass
        try:
            _browser_lock.release()
        except RuntimeError:
            pass


# ---------------------------------------------------------------- đọc chữ trên ảnh (dự phòng khi DeepSeek lỗi, xem doc_chu._read_batches)
# Đã dò thật 12/11/2026 (tài khoản đã đăng nhập, giao diện tiếng Việt): `input[type=file]` của Meta AI nhận NHIỀU ảnh một lần (multiple), đính 8 ảnh xếp dải rồi gửi thì đọc đúng
# cả 32 dải trong 13 giây. Nút "Gửi" bật khi ảnh tải xong (cùng dấu hiệu `ask_video` dùng; số vòng tròn tiến độ trên trang KHÔNG đáng tin vì luôn còn một cái). Meta AI dựng khối
# JSON thành khung xem dạng cây (Tree/Raw) nên `innerText` không còn là JSON đọc lại được: bắt trả lời bằng các dòng chữ thuần `số dải | chữ` rồi một dòng `DONE`.
OCR_IMAGES_MAX = 10            # số file tối đa mỗi tin gửi Meta AI (người dùng xác nhận và đã đo 12/11/2026: gửi 12 file thì trang chỉ nhận 10, nên 12, 16, 32 đều "chưa nhận xong")
OCR_UPLOAD_TIMEOUT = 120       # giây chờ mọi ảnh tải lên xong (nút Gửi bật)
OCR_ANSWER_TIMEOUT = 300       # giây chờ câu trả lời
OCR_LINE_RE = chat_web.OCR_LINE_RE                 # dùng chung với Grok (xem chat_web.OCR_REPLY_LINES, parse_ocr_reply)
OCR_REPLY_LINES = chat_web.OCR_REPLY_LINES
_OCR_THUMBS_SCRIPT = """(() => {
  const n = [...document.querySelectorAll('img')].filter((i) => i.offsetParent !== null && /^(blob|data):/.test(i.src)).length;
  const b = [...document.querySelectorAll('button')].find((x) => (x.getAttribute('aria-label') || '').trim() === 'Gửi');
  return JSON.stringify({thumbs: n, send: b ? !(b.disabled || b.getAttribute('aria-disabled') === 'true') : null});
})()"""


parse_ocr_reply = chat_web.parse_ocr_reply


@theo_doi("meta", "đọc chữ trên hình")
def ocr_images(images: list, languages: str = "Chinese", counts: list | None = None, kiem_tra_huy=None) -> list:
    """Đọc chữ in trên các dải hình bằng Meta AI (cùng ảnh xếp dải và cùng cách đánh số với `chat_web.ocr_images`, để thay thế nhau được). MỖI LẦN MỞ CUỘC TRÒ CHUYỆN MỚI.
    Trả một chuỗi cho MỖI DẢI (rỗng nếu không có chữ). Lỗi là MetaWebError. `kiem_tra_huy()` được gọi mỗi vòng chờ và tự ném lỗi khi người dùng huỷ."""
    import shutil
    import tempfile
    from pathlib import Path
    if not images:
        return []
    counts = list(counts) if counts else [1] * len(images)
    if len(counts) != len(images):
        raise MetaWebError("Số dải của từng ảnh không khớp số ảnh.")
    if len(images) > OCR_IMAGES_MAX:
        raise MetaWebError(f"Chỉ gửi được tối đa {OCR_IMAGES_MAX} ảnh mỗi lần cho {LABEL}.")
    n = sum(counts)
    prompt = chat_web.ocr_prompt(len(images), counts, languages, reply=OCR_REPLY_LINES, note="")
    tmp = Path(tempfile.mkdtemp(prefix="meta_ocr_"))
    try:
        paths = []
        for i, data in enumerate(images, 1):
            if not isinstance(data, (bytes, bytearray)) or not data or len(data) > chat_web.MAX_IMAGE_BYTES:
                raise MetaWebError("Ảnh đính kèm rỗng hoặc quá lớn.")
            duoi = ".png" if bytes(data[:4]) == b"\x89PNG" else ".jpg"
            p = tmp / f"khung-{i:02d}{duoi}"
            p.write_bytes(bytes(data))
            paths.append(str(p).replace("\\", "/"))
        if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
            raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
        try:
            cdp, sid = _page()
            _open_chat(cdp, sid, force_new=True)
            cdp.call("DOM.enable", session=sid)
            node, deadline = None, time.time() + O_CHON_FILE_CHO
            while not node and time.time() < deadline:
                doc = cdp.call("DOM.getDocument", {"depth": 1}, session=sid)
                node = cdp.call("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "input[type=file]"}, session=sid).get("nodeId")
                if not node:
                    time.sleep(0.5)
            if not node:
                raise MetaWebError("Không thấy ô chọn file của Meta AI: giao diện trang có thể đã đổi.")
            cdp.call("DOM.setFileInputFiles", {"files": paths, "nodeId": node}, session=sid)
            t0, stable = time.time(), 0
            while time.time() - t0 < OCR_UPLOAD_TIMEOUT:                     # đủ ảnh thu nhỏ và nút Gửi bật (ảnh tải xong), giữ qua 3 lần đọc liền để chắc
                if kiem_tra_huy:
                    kiem_tra_huy()
                try:
                    st = json.loads(chat_web._eval(cdp, sid, _OCR_THUMBS_SCRIPT))
                except Exception:
                    st = {}
                stable = stable + 1 if (int(st.get("thumbs") or 0) >= len(images) and st.get("send")) else 0
                if stable >= 3:
                    break
                time.sleep(0.5)
            else:
                raise MetaWebError(f"{LABEL} chưa nhận xong {len(images)} ảnh (quá lớn, quá nhiều hoặc bị từ chối).")
            _go_loi_nho(cdp, sid, prompt)                              # gõ rồi chờ khung soạn xử lý xong (lỗi #74 đến #80)
            if chat_web._eval(cdp, sid, _SEND_CLICK) is not True:
                raise _loi_khung_soan(cdp, sid, "Không bấm được nút Gửi của Meta AI.")
            t_send, last, changed = time.time(), "", time.time()
            while time.time() - t_send < OCR_ANSWER_TIMEOUT:
                if kiem_tra_huy:
                    kiem_tra_huy()
                time.sleep(0.7)
                cur = chat_web._eval(cdp, sid, "document.body.innerText") or ""
                if cur != last:
                    last, changed = cur, time.time()
                    continue
                out, done = parse_ocr_reply(cur, n)
                if done and time.time() - changed >= 1.5:                       # thấy dòng DONE và chữ đã đứng yên
                    _set_last(True)
                    if _session is not None:
                        _session["used"] = time.time()
                    return out
            raise MetaWebError(f"{LABEL} không trả lời đúng định dạng sau {OCR_ANSWER_TIMEOUT} giây.")
        except MetaWebError as e:
            _set_last(False, str(e))
            raise
        except RuntimeError as e:
            if not chat_web.tab_da_dong(e):
                raise
            err = _loi_dieu_khien(e)                                         # tab bị đóng giữa chừng (lỗi AI web #110)
            _set_last(False, str(err))
            raise err from None
        except Exception as e:
            err = _loi_dieu_khien(e)
            _set_last(False, str(err))
            raise err from None
        finally:
            _browser_lock.release()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- tạo / sửa ảnh bìa (dự phòng khi Gemini hết hạn mức)
# Đã dò thật 04/11/2026 (tài khoản đã đăng nhập, giao diện tiếng Việt): đính kèm ảnh bằng `input[type=file]` rồi gửi lời nhờ "Edit the attached image..." thì Meta AI tự hiểu
# là sửa ảnh ("Chỉnh sửa ảnh theo yêu cầu"), mất khoảng 35 giây và trả MỘT ảnh `<img alt="gallery/image_YYYYMMDD_HHMMSS.webp">` 2096x1184 (khổ 16:9 như ảnh gửi), host
# `scontent*.xx.fbcdn.net` (URL có chữ ký, không canvas được vì khác nguồn: tải bằng một tab riêng như Gemini). Trong lúc chạy có nút Dừng; có ảnh "Hình ảnh nội dòng" tạm
# thời (bản nháp) và bản sao ảnh gốc của người dùng (alt = tên tệp đã gửi, kể cả một thẻ so sánh "Giữ để so sánh") phải bỏ ra. MỖI LẦN MỞ CUỘC TRÒ CHUYỆN MỚI: ảnh trong
# cuộc trò chuyện cũ là cách Gemini từng bị lưu nhầm ảnh lượt trước (xem `gemini_web._chot_so_luot`).
GENERATE_TIMEOUT = 240
O_CHON_FILE_CHO = 20       # giây chờ ô chọn file hiện ra sau khi mở cuộc trò chuyện mới
MO_CHAT_SAU = 8.0          # giây sau khi gửi mà trang vẫn ở "/": Meta AI đôi khi KHÔNG tự chuyển sang đoạn chat mới (thanh bên hiện "Đoạn chat mới" đang quay, ảnh vẫn được tạo trong đó), nên tự mở nó
RE_CHAT = re.compile(r"^/prompt/[0-9a-fA-F-]{20,40}$")      # chỉ mở liên kết đúng dạng đoạn chat của Meta AI, host do code dựng (không điều hướng tới URL tuỳ ý)
GEN_SETTLE = 3.0           # giây ảnh kết quả đứng yên (và hết nút Dừng) mới coi là xong
GEN_KHONG_ANH_SAU = 25.0   # giây sau khi gửi mà hết nút Dừng, vẫn không có ảnh, chữ đứng yên: Meta AI từ chối/hỏi lại thay vì tạo ảnh
GEN_TAI_LAI_SAU = 45.0     # giây không thấy câu trả lời nào (trang chỉ có tin vừa gửi) thì tải lại đoạn chat để lấy kết quả; lượt bình thường ra ảnh khoảng 35 giây
GEN_TAI_LAI_TOI_DA = 3     # số lần tải lại tối đa trong một lượt
# Hạn tính từ lúc GỬI (09/12/2026, lỗi AI web #124, 08/12: vẫn chờ đủ 240 giây "nút Dừng hết, ảnh: không" dù đã có bản sửa #121): bản sửa #121 chỉ báo
# `MetaKhongPhanHoi` sau khi ĐẾM đủ `GEN_TAI_LAI_TOI_DA` lần tải lại, mà mỗi lần tải lại cần chữ trang đứng yên, đường dẫn khớp `RE_CHAT` và cách lần trước
# `GEN_TAI_LAI_SAU` giây; thiếu một điều kiện là không bao giờ tới bước báo lỗi. Nay quá hạn này mà đoạn chat vẫn chưa có câu trả lời nào (không ảnh, không chữ,
# không còn nút Dừng) thì báo luôn, dù đã tải lại mấy lần và chữ giao diện có đứng yên hay không. Nguyên nhân thật của #124 CHƯA biết: chẩn đoán nay kèm số lần
# tải lại, số giây thấy nút Dừng và số lần chữ trang đổi (`_chan_doan(..., them=)`).
GEN_KHONG_PHAN_HOI_SAU = 180.0
# Chữ giao diện nằm sau tin cuối trong `innerText` (nhóm ngày ở thanh bên, chữ mờ của ô nhập, chế độ trả lời): không phải câu trả lời của Meta AI (lỗi AI web #72, #73)
_CUOI_GIAO_DIEN = re.compile(r"(?:\s*(?:Hôm nay|Hôm qua|Hỏi Meta AI(?:\.\.\.|…)?|Ask Meta AI(?:\.\.\.|…)?|Tức thì|Today|Yesterday|Instant))+\s*$")
# Nhóm ngày của thanh bên ĐỨNG TRƯỚC câu trả lời (đoạn chat vừa được đẩy lên nhóm "Hôm nay"): lỗi AI web #98, chữ trích là “Hôm nay Đã xảy ra lỗi. Vui lòng thử lại.”
_DAU_GIAO_DIEN = re.compile(r"^\s*(?:(?:Hôm nay|Hôm qua|Today|Yesterday)\s+)+")
# Câu Meta AI tự báo lỗi thay cho câu trả lời (lỗi AI web #98: “Đã xảy ra lỗi. Vui lòng thử lại.”, gặp 3 lần 24 đến 25/11/2026 khi tạo ảnh bìa). Chỉ xét câu NGẮN
# (`LOI_META_DAI_TOI_DA`), và KHÔNG nhận "vui lòng thử lại" đứng một mình: lời từ chối kiểu "không thể sửa ảnh này, vui lòng thử lại với ảnh khác" vẫn là trả lời bằng chữ.
_LOI_META_RE = re.compile(r"đã xảy ra lỗi|đã có lỗi xảy ra|có lỗi xảy ra|something went wrong|an error occurred", re.I)
LOI_META_DAI_TOI_DA = 160
GEN_THU_LAI_LOI_META = 1   # Meta tự báo lỗi khi tạo ảnh: thử lại chừng này lần ở đoạn chat MỚI (Meta tự bảo "Vui lòng thử lại"; mỗi lần ~1 phút)
GEN_NGHI_THU_LAI = 5.0     # giây nghỉ trước lần thử lại đó


def _bo_giao_dien(text: str) -> str:
    """Bỏ chữ giao diện ở đầu và cuối (nhóm ngày ở thanh bên, chữ mờ của ô nhập, chế độ trả lời), gộp khoảng trắng."""
    return " ".join(_CUOI_GIAO_DIEN.sub("", _DAU_GIAO_DIEN.sub("", str(text or ""))).split())


def _meta_bao_loi(gon: str) -> bool:
    """`gon` (đã bỏ chữ giao diện) là câu Meta AI tự báo lỗi, không phải câu trả lời."""
    return 0 < len(gon) <= LOI_META_DAI_TOI_DA and bool(_LOI_META_RE.search(gon))


_IMG_SCRIPT = """(() => {
  const subido = __TEN__;
  const tatca = [...document.querySelectorAll('img')];
  const bangoc = tatca.filter((i) => (i.alt || '') === subido).map((i) => i.src);
  const imgs = tatca.filter((i) => i.complete && i.naturalWidth > 400 && (i.alt || '') !== subido && !bangoc.includes(i.src)
      && !/orbit-logo|meta-ai-/i.test(i.src) && !/nội dòng|inline/i.test(i.alt || ''))
    .map((i) => ({src: i.src, w: i.naturalWidth, h: i.naturalHeight, alt: i.alt || ''}));
  return JSON.stringify({imgs: imgs, stop: !!document.querySelector('button[aria-label*="Dừng"], button[aria-label*="Stop"]'), path: location.pathname,
    hrefs: [...document.querySelectorAll('a[href*="/prompt/"]')].map((a) => a.getAttribute('href')),
    text: ((document.body && document.body.innerText) || '').slice(-700)});
})()"""


def chon_anh_ket_qua(imgs: list) -> dict | None:
    """Chọn ảnh kết quả trong các ảnh không phải ảnh người dùng/logo: ưu tiên ảnh có alt `gallery/...` (ảnh Meta AI vừa tạo), không thì ảnh lớn nhất."""
    if not imgs:
        return None
    for i in reversed(imgs):
        if str(i.get("alt") or "").startswith("gallery/"):
            return i
    return max(imgs, key=lambda i: int(i.get("w") or 0) * int(i.get("h") or 0))


def _chup_anh(cdp, sid, src: str) -> bytes | None:
    """Phương án cuối khi không tải được URL ảnh: cuộn ảnh vào giữa khung nhìn rồi chụp đúng khung ảnh (độ phân giải theo khung hiển thị)."""
    try:
        raw = chat_web._eval(cdp, sid, "(() => { const i = [...document.querySelectorAll('img')].find((x) => x.src === " + json.dumps(src) + "); if (!i) return null; "
                                       "i.scrollIntoView({block: 'center', inline: 'center'}); const r = i.getBoundingClientRect(); "
                                       "return JSON.stringify({x: r.x, y: r.y, width: r.width, height: r.height}); })()")
        time.sleep(0.8)
        r = json.loads(raw) if raw else None
        if not r or r["width"] < 100 or r["height"] < 60:
            return None
        raw = chat_web._eval(cdp, sid, "(() => { const i = [...document.querySelectorAll('img')].find((x) => x.src === " + json.dumps(src) + "); const r = i.getBoundingClientRect(); "
                                       "return JSON.stringify({x: r.x, y: r.y, width: r.width, height: r.height}); })()")
        r = json.loads(raw)
        shot = cdp.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False,
                                                    "clip": {"x": r["x"], "y": r["y"], "width": r["width"], "height": r["height"], "scale": 1}}, session=sid, timeout=30)
        return base64.b64decode(shot.get("data") or "")
    except Exception:
        return None


def _chan_doan(st: dict, them: str = "") -> str:
    """Mô tả ngắn trạng thái trang lúc hết giờ (đường dẫn, còn nút Dừng không, các ảnh lớn đang thấy, đuôi chữ): chỉ dữ liệu giao diện, không có URL ảnh hay mã đăng nhập.
    `them`: diễn biến của lượt (số lần tải lại, giây thấy nút Dừng, số lần chữ đổi), nối vào cuối."""
    if not st:
        return "không đọc được trang" + (f", {them}" if them else "")
    anh = [f"{i.get('w')}x{i.get('h')} alt={str(i.get('alt') or '')[:24]!r}" for i in (st.get("imgs") or [])[:4]]
    duong_dan = str(st.get("path") or "")
    return (f"đường dẫn {duong_dan[:12]}{'' if RE_CHAT.match(duong_dan) or not duong_dan.startswith('/prompt') else ' (KHÔNG khớp RE_CHAT)'}, "
            f"{len(st.get('hrefs') or [])} đoạn chat ở thanh bên, nút Dừng {'còn' if st.get('stop') else 'hết'}, ảnh: {anh or 'không'}, "
            f"đuôi chữ: {' '.join(str(st.get('text') or '').split())[-110:]!r}" + (f", {them}" if them else ""))


def _chu_tra_loi(text: str, prompt: str, chac: bool = False) -> str:
    """Chữ Meta AI thật sự trả lời: phần sau tin vừa gửi, đã bỏ chữ giao diện ở cuối. Rỗng = Meta AI CHƯA trả lời (lỗi AI web #72, #73: đuôi lời nhờ cộng "Hôm nay Hỏi Meta AI... Tức thì"
    từng bị báo là "trả lời bằng chữ"). `chac`: trang vừa tải lại, chưa thấy tin vừa gửi thì coi như chưa có câu trả lời (xem `_phan_moi`)."""
    phan = _phan_moi("", unicodedata.normalize("NFC", str(text or "")), unicodedata.normalize("NFC", prompt), chac=chac)
    return _bo_giao_dien(phan)


@theo_doi("meta", "tạo ảnh bìa")
def generate_cover(src: Path | None, dst: Path, prompt: str, key: str | None = None) -> None:
    # `src` = None: tạo ảnh từ chữ, không đính ảnh gốc (tab Nội dung)
    """Gửi ảnh `src` và lời nhờ `prompt` cho Meta AI (cuộc trò chuyện MỚI), lưu ảnh nhận được ra `dst` (JPEG). Cùng chữ ký với `gemini_web.generate_cover` để nối
    làm dự phòng; `key` không dùng (không có cách lấy lại ảnh của lượt treo). Ném MetaWebError khi lỗi (chưa đăng nhập, không nhận ảnh, từ chối, hết giờ).
    Meta tự báo lỗi ("Đã xảy ra lỗi. Vui lòng thử lại.", lỗi AI web #98) hoặc không trả lời gì kể cả sau khi tải lại đoạn chat (#121) thì thử lại
    `GEN_THU_LAI_LOI_META` lần ở đoạn chat mới rồi mới ném `MetaLoiPhiaMeta` / `MetaKhongPhanHoi`."""
    for lan in range(GEN_THU_LAI_LOI_META + 1):
        try:
            return _tao_anh_mot_luot(src, dst, prompt, key)
        except (MetaLoiPhiaMeta, MetaKhongPhanHoi) as e:
            if lan >= GEN_THU_LAI_LOI_META:
                loi = type(e)(f"{e} Đã thử lại {lan} lần ở đoạn chat mới." if lan else str(e))
                if isinstance(getattr(e, "chan_doan", None), str):
                    loi.chan_doan = e.chan_doan
                _set_last(False, str(loi))
                raise loi from None
            time.sleep(GEN_NGHI_THU_LAI)


def _tao_anh_mot_luot(src: Path | None, dst: Path, prompt: str, key: str | None = None) -> None:
    """Một lượt của `generate_cover`: mở đoạn chat MỚI, gửi, chờ ảnh."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise MetaWebError(f"Đang mở cửa sổ đăng nhập {LABEL}, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    thu_muc = Path(tempfile.mkdtemp(prefix="meta-anh-"))
    try:
        ten_tep = f"ar-{secrets.token_hex(4)}.jpg"
        if src is not None:
            tep = thu_muc / ten_tep                       # tên riêng để nhận ra ảnh người dùng trong trang (alt = tên tệp) và bỏ ra khỏi ảnh kết quả
            try:
                tep.write_bytes(base64.b64decode(gemini_web._prepare_image(Path(src))))
            except gemini_web.GeminiWebError as e:
                raise MetaWebError(str(e)) from None
        cdp, sid = _page()
        _open_chat(cdp, sid, force_new=True)
        if src is not None:
            cdp.call("DOM.enable", session=sid)
            # Ô nhập hiện trước ô đính kèm: trang vừa mở thì chờ ô chọn file xuất hiện (lần chạy thật 04/11/2026: bỏ cuộc ngay làm hỏng cả lượt); lấy `nodeId` và đặt
            # file trong cùng vòng thử lại vì trang có thể dựng lại giữa hai lệnh (lỗi AI web #84: "Could not find node with given id").
            _dat_file_vao_o_chon(cdp, sid, {}, [str(tep)], cho=O_CHON_FILE_CHO)
            t0 = time.time()
            while time.time() - t0 < UPLOAD_TIMEOUT:      # nút Gửi chỉ bật khi ảnh đã tải xong
                s = chat_web._eval(cdp, sid, _SEND_STATE)
                if s and not json.loads(s).get("disabled"):
                    break
                time.sleep(0.25)
            else:
                raise MetaWebError(f"{LABEL} chưa nhận xong ảnh (quá lớn hoặc bị từ chối).")
        kich_ban = _IMG_SCRIPT.replace("__TEN__", json.dumps(ten_tep))
        try:                                           # các đoạn chat đã có TRƯỚC khi gửi: đoạn mới xuất hiện sau đó là của lượt này
            truoc = set(json.loads(chat_web._eval(cdp, sid, kich_ban) or "{}").get("hrefs") or [])
        except Exception:
            truoc = set()
        if src is None and not _cho_khung_soan(cdp, sid):         # tạo ảnh từ chữ: chưa có bước chờ ảnh tải lên nên chờ thanh soạn tin dựng xong ở đây
            raise _loi_khung_soan(cdp, sid, f"Không thấy nút Gửi của {LABEL} sau {int(GUI_CHO_KHUNG)} giây: trang chưa dựng xong khung soạn tin hoặc giao diện đã đổi.")
        _go_loi_nho(cdp, sid, prompt)                             # lỗi #74 đến #80: bấm Gửi ngay sau khi gõ thì Meta lưu tin mà không bao giờ trả lời
        if chat_web._eval(cdp, sid, _SEND_CLICK) is not True:
            raise _loi_khung_soan(cdp, sid, f"Không bấm được nút Gửi của {LABEL}.")
        t_gui = time.time()
        last_src, doi_tu, text_cu, text_doi, st_cuoi, da_mo = "", t_gui, "", t_gui, {}, False
        so_tai_lai, tai_lai_luc = 0, t_gui
        giay_dung, so_lan_doi_chu, luc_doc_truoc = 0.0, 0, t_gui        # diễn biến của lượt, cho chẩn đoán (lỗi #124)

        def dien_bien(luc: float) -> str:
            return (f"đã tải lại {so_tai_lai} lần, thấy nút Dừng {int(giay_dung)} giây, chữ trang đổi {so_lan_doi_chu} lần "
                    f"(lần cuối cách {int(luc - text_doi)} giây), {int(luc - t_gui)} giây sau khi gửi")
        while time.time() - t_gui < GENERATE_TIMEOUT:
            time.sleep(1.0)
            try:
                st = json.loads(chat_web._eval(cdp, sid, kich_ban) or "{}")
            except Exception:
                continue
            now = time.time()
            st_cuoi = st
            if st.get("stop"):
                giay_dung += now - luc_doc_truoc
            luc_doc_truoc = now
            if not da_mo and not str(st.get("path") or "").startswith("/prompt") and now - t_gui >= MO_CHAT_SAU:
                moi = [h for h in (st.get("hrefs") or []) if RE_CHAT.match(str(h)) and h not in truoc]
                if moi:                                # trang không tự chuyển: mở đoạn chat mới nhất (đầu danh sách), ảnh được tạo ở đó
                    da_mo = True
                    cdp.call("Page.navigate", {"url": URL.rstrip("/") + moi[0]}, session=sid, timeout=PAGE_TIMEOUT)
                    last_src, doi_tu, text_cu, text_doi = "", time.time(), "", time.time()
                    continue
            cac_anh = st.get("imgs") or []
            if so_tai_lai:                             # sau khi tải lại, ảnh gốc đã gửi có thể không còn alt = tên tệp: chỉ nhận ảnh Meta AI tạo, kẻo lưu nhầm ảnh gốc làm kết quả
                cac_anh = [i for i in cac_anh if str(i.get("alt") or "").startswith("gallery/")]
            anh = chon_anh_ket_qua(cac_anh)
            if st.get("text") != text_cu:
                so_lan_doi_chu += 1 if text_cu else 0                 # lần đọc đầu (sau khi gửi / tải lại) không tính là đổi
                text_cu, text_doi = st.get("text"), now
            if anh:
                if anh["src"] != last_src:
                    last_src, doi_tu = anh["src"], now
                    continue
                if not st.get("stop") and now - doi_tu >= GEN_SETTLE:
                    data = gemini_web.load_resource(cdp, sid, anh["src"]) or _chup_anh(cdp, sid, anh["src"])
                    if not data or len(data) < 5000:
                        raise MetaWebError(f"{LABEL} đã tạo ảnh nhưng app không tải được ảnh về. Hãy thử lại.")
                    try:
                        gemini_web._save_jpeg(data, Path(dst))
                    except gemini_web.GeminiWebError as e:
                        raise MetaWebError(str(e)) from None
                    _set_last(True)
                    if _session is not None:
                        _session["used"] = time.time()
                    return
                continue
            if not st.get("stop") and now - t_gui >= GEN_KHONG_ANH_SAU and str(st.get("path") or "").startswith("/prompt"):
                yen = now - text_doi >= GEN_SETTLE
                het_han = now - t_gui >= GEN_KHONG_PHAN_HOI_SAU
                if not yen and not het_han:
                    continue
                gon = _chu_tra_loi(st.get("text"), prompt, chac=da_mo or so_tai_lai > 0)
                if gon and not yen:
                    continue                                   # Meta đang viết chữ: chờ chữ đứng yên rồi mới xét
                if gon and _meta_bao_loi(gon):
                    raise MetaLoiPhiaMeta(f"{LABEL} báo lỗi thay vì tạo ảnh: “{gon}” (lỗi phía máy chủ Meta).")
                if gon:
                    raise MetaWebError(f"{LABEL} không tạo ảnh mà trả lời bằng chữ: “{gon[-220:]}”")
                duong_dan = str(st.get("path") or "")     # chưa có câu trả lời nào: trang có thể không tự cập nhật kết quả, tải lại đúng đoạn chat này
                if not het_han and so_tai_lai < GEN_TAI_LAI_TOI_DA and now - tai_lai_luc >= GEN_TAI_LAI_SAU and RE_CHAT.match(duong_dan):
                    so_tai_lai += 1
                    cdp.call("Page.navigate", {"url": URL.rstrip("/") + duong_dan}, session=sid, timeout=PAGE_TIMEOUT)
                    tai_lai_luc = time.time()
                    last_src, doi_tu, text_cu, text_doi = "", tai_lai_luc, "", tai_lai_luc
                elif het_han or (so_tai_lai >= GEN_TAI_LAI_TOI_DA and now - tai_lai_luc >= GEN_TAI_LAI_SAU):
                    # Đã tải lại đủ lần (#121) hoặc đã quá `GEN_KHONG_PHAN_HOI_SAU` (#124) mà đoạn chat vẫn chỉ có tin vừa gửi: Meta đã lưu tin mà không trả lời,
                    # chờ tiếp tới hết GENERATE_TIMEOUT không giúp gì; báo sớm để `generate_cover` thử lại ở đoạn chat mới.
                    e = MetaKhongPhanHoi(f"{LABEL} không phản hồi lời nhờ tạo ảnh: đoạn chat chỉ có tin vừa gửi, kể cả sau {so_tai_lai} lần tải lại "
                                         f"({int(now - t_gui)} giây).")
                    e.chan_doan = _chan_doan(st, dien_bien(now))
                    raise e
        e = MetaWebError(f"{LABEL} không tạo xong ảnh sau {GENERATE_TIMEOUT} giây.")
        e.chan_doan = _chan_doan(st_cuoi, dien_bien(time.time()))      # thuộc tính, không vào thông báo: lỗi trùng gộp một dòng ở bảng lỗi AI web
        raise e
    except MetaWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        err = _loi_dieu_khien(e)                      # kết nối DevTools có thể đã hỏng: lần sau mở lại cửa sổ
        _set_last(False, str(err))
        raise err from None
    finally:
        shutil.rmtree(thu_muc, ignore_errors=True)
        _browser_lock.release()


_CLEAN_META_SCRIPT = r"""(async (keep) => {
  const CHAT = 'a[href*="/c/"], a[href*="/chat/"], a[href*="/prompt/"], a[href*="/conversation/"]';
  // Đã đo 27/10/2026: thanh bên của Meta AI mặc định ĐÓNG (nút "Mở thanh bên"), khi đóng không có link đoạn chat nào trong DOM;
  // mở xong nút đổi nhãn thành "Bật/tắt thanh bên" nên chỉ bấm khi còn nhãn "Mở".
  if (!document.querySelector(CHAT)) {
    const open = [...document.querySelectorAll('button[aria-label]')].find(b => /^(mở thanh bên|open sidebar)/i.test((b.getAttribute('aria-label') || '').trim()));
    if (open) open.click();
  }
  // Thanh bên tải chậm: chờ tới ~6 giây cho tới khi có link đoạn chat
  for (let k = 0; k < 12 && !document.querySelector(CHAT); k++) await new Promise(r => setTimeout(r, 500));
  // Chưa đăng nhập thì trang có nút "Đăng nhập" và thanh bên không có lịch sử
  const signedOut = [...document.querySelectorAll('button, a')].some(b => /^(đăng nhập|log in|sign in)$/i.test((b.innerText || '').trim()));
  const items = [...document.querySelectorAll(CHAT)];
  const unique = [];
  const seen = new Set();
  for (const it of items) {
    const href = it.getAttribute('href') || '';
    if (href && !seen.has(href)) { seen.add(href); unique.push(it); }
  }
  if (!unique.length) {
    // Không có link đoạn chat: trả hình dạng đường dẫn của mọi link trong trang (mã thay bằng *, không có tiêu đề) để chỉnh selector
    const shapes = [...new Set([...document.querySelectorAll('a[href]')].map(a => (a.getAttribute('href') || '').split('?')[0].replace(/[0-9A-Za-z_-]{8,}/g, '*')))].slice(0, 12);
    return JSON.stringify({ ok: true, deleted: 0, total: 0, kept: 0, signed_out: signedOut, shapes: shapes, path: location.pathname.replace(/[0-9A-Za-z_-]{8,}/g, '*') });
  }
  if (unique.length <= keep) {
    return JSON.stringify({ ok: true, deleted: 0, total: unique.length, kept: unique.length });
  }
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const plain = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const MORE = 'button[aria-label*="tùy chọn" i], button[aria-label*="tuỳ chọn" i], button[aria-label*="thêm" i], button[aria-label*="more" i], button[aria-label*="option" i], button[aria-label*="menu" i], button[aria-label*="thao tác" i], [aria-haspopup="menu"], [aria-haspopup="true"]';
  const hover = (el) => ['pointerover', 'mouseover', 'mouseenter', 'pointermove', 'mousemove'].forEach(t => el.dispatchEvent(new MouseEvent(t, {bubbles: true})));
  // Nút ⋯ thường chỉ được dựng/hiện khi rê chuột vào mục: rê chuột rồi tìm từ link lên tối đa 5 cấp cha.
  // Dừng leo khi cấp cha chứa nhiều hơn một link đoạn chat: nút tìm được sẽ là của đoạn chat khác.
  const findMore = (it) => {
    for (let el = it, n = 0; el && n < 6; el = el.parentElement, n++) {
      if (el.querySelectorAll(CHAT).length > 1) return null;
      const b = el.querySelector(MORE);
      if (b) return b;
    }
    return null;
  };
  // Menu kiểu Radix mở khi nhận pointerdown, không mở bằng click() đơn thuần: gửi đủ chuỗi sự kiện chuột như người bấm.
  const press = (el) => {
    const o = {bubbles: true, cancelable: true, button: 0, pointerType: 'mouse', isPrimary: true};
    el.dispatchEvent(new PointerEvent('pointerdown', o)); el.dispatchEvent(new MouseEvent('mousedown', o));
    el.dispatchEvent(new PointerEvent('pointerup', o)); el.dispatchEvent(new MouseEvent('mouseup', o));
    el.dispatchEvent(new MouseEvent('click', o));
  };
  // Cấu trúc quanh mục chat (chỉ tên thẻ, class, role, nhãn nút cắt ngắn; không có tiêu đề) để chỉnh selector khi trang đổi giao diện.
  const dump = (it) => {
    const out = [];
    for (let el = it, n = 0; el && n < 5; el = el.parentElement, n++) {
      const kids = [...el.querySelectorAll('button, [role="button"], [aria-haspopup]')].slice(0, 4).map(b => b.tagName.toLowerCase() + '/' + (b.getAttribute('role') || '') + '/' + (b.getAttribute('aria-label') || '').slice(0, 24));
      out.push(el.tagName.toLowerCase() + '.' + String(el.className || '').split(' ').filter(Boolean).slice(0, 2).join('.') + '[' + kids.join(';') + ']');
    }
    return out.join(' < ');
  };
  const pick = async (sel, re, tries = 8) => {
    for (let k = 0; k < tries; k++) {
      const el = [...document.querySelectorAll(sel)].find(m => re.test(plain(m.innerText)));
      if (el) return el;
      await wait(150);
    }
    return null;
  };
  // Sau mỗi lần xoá danh sách có thể dựng lại: lấy lại mục theo link thay vì giữ tham chiếu cũ
  const hrefs = unique.slice(keep).map(el => el.getAttribute('href'));
  let deleted = 0, error = '';
  for (const href of hrefs) {
    const it = [...document.querySelectorAll('a[href]')].find(a => a.getAttribute('href') === href);
    if (!it) continue;                                     // đã biến mất
    try {
      it.scrollIntoView({ block: 'center' });
      hover(it);
      if (it.parentElement) hover(it.parentElement);
      await wait(250);
      const moreBtn = findMore(it);
      if (!moreBtn) { error = 'không thấy nút ⋯ cạnh đoạn chat. Cấu trúc: ' + dump(it); break; }
      press(moreBtn);
      const delBtn = await pick('div[role="menuitem"], [role="menuitem"], button, [role="button"]', /xoa|delete/);
      if (!delBtn) {
        // Liệt kê chữ của các mục menu vừa hiện (nhãn giao diện, không có tiêu đề chat) để chỉnh bộ chọn
        const shown = [...document.querySelectorAll('[role="menu"] *, [role="menuitem"], [role="dialog"] *, [role="listbox"] *, [data-radix-popper-content-wrapper] *')]
          .map(e => (e.children.length ? '' : (e.innerText || e.getAttribute('aria-label') || '')).trim()).filter(Boolean);
        error = 'menu của đoạn chat không có mục Xoá. Nút đã bấm: ' + moreBtn.tagName.toLowerCase() + '/' + (moreBtn.getAttribute('aria-label') || '').slice(0, 24) +
          '; menu hiện: [' + [...new Set(shown)].slice(0, 10).map(s => s.slice(0, 24)).join(' | ') + ']';
        break;
      }
      press(delBtn);
      const confirmBtn = await pick('[role="dialog"] button, [role="alertdialog"] button', /xoa|delete/);
      if (!confirmBtn) { error = 'không thấy nút xác nhận xoá'; break; }
      press(confirmBtn);
      deleted++;
      await wait(600);
    } catch (e) { error = 'lỗi khi bấm: ' + (e && e.message || e); break; }
  }
  return JSON.stringify({ ok: !error, error: error, deleted: deleted, total: unique.length, kept: keep });
})"""


def clean_old_sessions(keep: int = 2) -> dict:
    """Xóa các đoạn session chat cũ của Meta AI, chừa lại `keep` đoạn chat gần nhất. Trả {ok, deleted, kept}."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise MetaWebError(f"{LABEL} đang bận, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        _open_chat(cdp, sid, url=URL, force_new=True)
        time.sleep(1.0)
        script = f"({_CLEAN_META_SCRIPT})({int(keep)})"
        res_raw = cdp.call("Runtime.evaluate", {"expression": script, "awaitPromise": True, "returnByValue": True}, session=sid, timeout=60)
        val = (res_raw.get("result") or {}).get("value")
        res = json.loads(val) if isinstance(val, str) else {}
        total = int(res.get("total") or 0)
        if not total and res.get("signed_out"):
            raise MetaWebError(f"Chưa đăng nhập {LABEL} (trang đang hiện nút Đăng nhập): hãy bấm Đăng nhập ở thẻ Meta AI trước khi dọn.")
        if not total:
            shapes =", ".join(str(s) for s in (res.get("shapes") or [])[:12])
            raise MetaWebError(f"Không thấy đoạn chat nào trong thanh bên của {LABEL}: giao diện trang có thể đã đổi hoặc chưa đăng nhập. "
                               f"Trang đang ở {res.get('path') or '?'}; các link trong trang: {shapes or 'không có'}.")
        if not res.get("ok") and not int(res.get("deleted") or 0):
            # Không xoá được đoạn nào: báo lỗi thật, không giả vờ "dọn xong" (trước đây luôn trả ok với deleted = 0)
            raise MetaWebError(f"Không dọn được đoạn chat của {LABEL} ({total} đoạn): {res.get('error') or 'trang không trả kết quả'}. Giao diện trang có thể đã đổi.")
        # Không đổi `last_session_url`: đó là đoạn chat của lần NGHE VIDEO gần nhất (cho `hoi_tiep`), không phải đoạn chat mới nhất ở thanh bên
        # (có thể là đoạn chat dịch hay tạo ảnh); đoạn chat đó bị dọn thì `hoi_tiep` tự nhận ra và báo lỗi.
        return {
            "ok": True,
            "note": res.get("error") or "",
            "provider": "meta",
            "label": LABEL,
            "deleted": int(res.get("deleted") or 0),
            "kept": int(res.get("kept") or min(int(res.get("total") or 0), keep)),
            "total": int(res.get("total") or 0),
        }
    finally:
        _browser_lock.release()
