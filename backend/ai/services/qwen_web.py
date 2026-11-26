"""Qwen (chat.qwen.ai) qua một cửa sổ Edge/Chrome THẬT, cùng cách làm với `grok_web.py` và `meta_web.py`.

Người dùng (13/11/2026): "tích hợp chat.qwen.ai thay cho Grok nếu Grok đến giới hạn limit, thông báo". Qwen là nơi THAY Grok khi Grok báo hết lượt (xem `grok_web.GrokHetLuot`): cùng hai việc
Grok làm (đọc chữ in trên các dải hình `ocr_images`, nghe MỘT file âm thanh lấy lời gốc và cảm xúc `nghe_am_thanh`), cùng chữ ký hàm và cùng định dạng lời nhờ/câu trả lời để thay nhau được.

Đăng nhập: một lần bằng cửa sổ thường không có cổng gỡ lỗi (nên dùng TÀI KHOẢN PHỤ), phiên nằm trong hồ sơ trình duyệt riêng `data/login/qwen-web/`, không đụng hồ sơ của người dùng. Token/cookie
không bao giờ ra khỏi hồ sơ đó: ta chỉ hỏi trang "đã đăng nhập chưa" (đúng/sai).

ĐÃ ĐO (13/11/2026, chưa đăng nhập, hồ sơ trắng): chat.qwen.ai không bị Cloudflare chặn, có `textarea` ("Ask Qwen"), `input[type=file]` nhận nhiều file (accept rỗng), nút "Log in"/"Sign up", nút gửi
`button.send-button` (aria-label "Send"). Khách (chưa đăng nhập) bị hỏi năm sinh ("Confirm your age") và KHÔNG thấy thẻ đính kèm sau khi chọn file, nên phải đăng nhập mới dùng được.
ĐÃ ĐO THẬT (13/11/2026, tài khoản gói Free đã đăng nhập, giao diện tiếng Anh, "Qwen3.7-Plus" chế độ Auto):
- `input[type=file]` có sẵn (nằm trong `.mode-select`) KHÔNG đính được file: `DOM.setFileInputFiles` lên nó không hiện gì và Qwen trả lời "There is no audio file attached". Đường thật: bấm CHUỘT THẬT
  (`Input.dispatchMouseEvent`; `.click()` bằng JS không được tính là thao tác người dùng) vào `.mode-select-open` ("Select Mode"), rồi vào mục "Upload attachment (file, image, video, audio)"; bật trước
  `Page.setInterceptFileChooserDialog` thì trang phát sự kiện `Page.fileChooserOpened` (mode `selectMultiple`, kèm `backendNodeId`) và ta nhét file bằng `DOM.setFileInputFiles` với `backendNodeId` đó.
- Thẻ ảnh đính ở `.file-card-list .vision-item-container` (đang tải: lớp `-uploading` và `.vision-item-loading-icon`). Thẻ file đính ở `.file-card-list .fileitem-btn` (tên `.fileitem-file-name-text`, đuôi `.fileitem-file-name-ext`, nút bỏ `.close-button`); đang tải/xử lý thì có `.fileitem-loading-icon`. Mp3 23 KB (5 giây tiếng nói)
  mất khoảng 40 giây mới hết biểu tượng đang tải (chưa rõ file lớn thì bao lâu). Nút gửi `button.send-button` luôn có (không có thuộc tính disabled), Enter trong `textarea.message-input-textarea` gửi được.
- Qwen NHẬN mp3 và NGHE ĐƯỢC: tiếng nói thử "Hello. This is a short test. The weather is very nice today." trả đúng `0.48 | Hello.`, `1.28 | This is a short test.`, `3.52 | The weather is very nice today.`
  (đúng dòng `giây | câu` theo lời nhờ). Sau tin đầu địa chỉ thành `https://chat.qwen.ai/c/<uuid>`. Khung chat hiện trình phát âm thanh trong tin của người dùng.
CHƯA ĐO: dung lượng/thời lượng tối đa của file, số ảnh tối đa mỗi tin, câu báo hết lượt của gói Free (regex `_GIOI_HAN_RE` là dự đoán), nghe tiếng Việt/Trung và nhãn cảm xúc. Các selector nằm ở hằng đầu file (QWEN_*).
"""

import atexit
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.ai.services import chat_web, grok_web
from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "Qwen"
URL = "https://chat.qwen.ai/"
CONFIG_FILE = THU_MUC_DU_LIEU / "qwenweb.json"
PROFILE = chat_web.PROFILE_ROOT / "qwen-web"
INPUT_SELECTOR = os.environ.get("QWEN_INPUT_SELECTOR") or 'textarea, [contenteditable="true"], [role="textbox"]'
SEND_SELECTOR = os.environ.get("QWEN_SEND_SELECTOR") or 'button.send-button, button[aria-label="Send"], button[aria-label="Gửi"]'
MENU_SELECTOR = os.environ.get("QWEN_MENU_SELECTOR") or '.mode-select-open, [aria-label="Select Mode"]'                    # nút mở menu (có mục "Upload attachment"), ĐÃ ĐO
ATTACH_SELECTOR = os.environ.get("QWEN_ATTACH_SELECTOR") or ".file-card-list > *"                                            # thẻ đã đính trong khung soạn tin: file `.fileitem-btn`, ảnh `.vision-item-container`, ĐÃ ĐO
BUSY_SELECTOR = os.environ.get("QWEN_BUSY_SELECTOR") or ".fileitem-loading-icon, .vision-item-loading-icon"                  # dấu "đang tải/xử lý" trên thẻ file / thẻ ảnh, ĐÃ ĐO
TOAST_LOI_SELECTOR = os.environ.get("QWEN_TOAST_LOI_SELECTOR") or '[class*="toast-error" i]'                                   # thông báo đỏ của trang (định dạng file không hỗ trợ...), ĐÃ ĐO
MUC_TAI_LEN_RE = r"upload attachment|tải (lên )?(tệp|file)|đính kèm"                                                           # chữ của mục tải file trong menu (cờ i)

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
QUEUE_TIMEOUT = 900
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0
LOGIN_CHO = 8.0                 # giây trang vẫn mời đăng nhập mới kết luận là chưa đăng nhập (tiêu đề trang đôi khi hiện nút "Log in" trước khi biết phiên)
NGHI_SAU_HET_LUOT = int(os.environ.get("QWEN_NGHI_HET_LUOT") or 30 * 60)
# Tải file lên Qwen hỏng (toast "Upload failed. Please try again after your network connection is restored."): ĐÃ ĐO 20/11/2026 lỗi kéo dài ít nhất từ 11:30 tới 13:05,
# hỏng cả ở cuộc MỚI với mp3 8 giây (32 KB), trong khi Qwen chat chữ vẫn chạy. Mỗi lần thử mất ~60 giây chờ thẻ file rồi mới báo lỗi, và nghe bù gọi tới 3 khoảng x 2 lượt
# (lỗi AI web #55: 7 lần ~7 phút cho một video). Nên hỏng một lần thì nghỉ GỬI FILE chừng này giây (đọc chữ trên hình và nghe âm thanh bỏ qua Qwen ngay); dịch chữ không bị ảnh hưởng.
NGHI_SAU_TAI_LEN_HONG = int(os.environ.get("QWEN_NGHI_TAI_LEN") or 20 * 60)
_TAI_LEN_HONG_RE = re.compile(r"upload failed|network connection|tải (file |tệp )?lên (không thành công|thất bại)", re.I)

OCR_IMAGES_MAX = int(os.environ.get("QWEN_OCR_ANH") or 10)       # CHƯA đo: số ảnh mỗi tin Qwen nhận được; lấy mức thận trọng (cùng cỡ Meta AI), người dùng chỉnh bằng QWEN_OCR_ANH
OCR_UPLOAD_TIMEOUT = 180
OCR_ANSWER_TIMEOUT = 420
NGHE_UPLOAD_TIMEOUT = 300
NGHE_GIAY_MOI_MB = 6
NGHE_ANSWER_TIMEOUT = 900
NGHE_HE_SO_TRA_LOI = 0.5
NGHE_DOAN_GIAY = int(os.environ.get("QWEN_NGHE_DOAN") or 0) or None   # None = cùng mức với Grok (`phu_de_grok.DOAN_GIAY`): gửi TRỌN một file, chỉ cắt khi file vượt dung lượng 150 MB (người dùng 13/11/2026: Qwen cho tải file lớn như Grok, không cần cắt nhỏ). Dung lượng/thời lượng tối đa thật của Qwen CHƯA đo; đặt QWEN_NGHE_DOAN=<giây> nếu Qwen từ chối file dài
DINH_KEM_BAO_TIEN = 5.0         # giây giữa hai lần báo "đang tải file lên (N giây)" trong lúc chờ (Qwen xử lý file khá lâu)
DINH_KEM_YEN = 3                # số lần đọc liên tiếp (mỗi lần ~1 giây) thấy thẻ đính kèm đủ và hết "đang tải" thì coi file đã lên xong
DINH_KEM_KHONG_THAY = 25.0      # giây không thấy thẻ đính kèm nào xuất hiện: Qwen không nhận file (hoặc đổi giao diện), báo lỗi thay vì chờ hết giờ (đã đo: thẻ hiện sau ~2 giây)

CUOC_RE = re.compile(r"^https://chat\.qwen\.ai/c/[0-9A-Za-z_-]+(?:[/?#].*)?$")
_GIOI_HAN_RE = re.compile(r"daily (usage )?(limit|quota)|usage limit|reached (your|the|today'?s) (daily )?(limit|quota|usage)|quota (exceeded|reached)|too many requests|rate limit|"
                          r"đã đạt giới hạn|hết lượt|vượt quá (giới hạn|hạn mức)|đạt giới hạn sử dụng", re.I)
_CUOC_KHONG_DUNG = re.compile(r"conversation (is )?(too long|full)|context (window|length|limit)|quá dài|cửa sổ ngữ cảnh|start a new (chat|conversation)|bắt đầu (cuộc )?(trò chuyện|chat) mới", re.I)

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False


class QwenWebError(RuntimeError):
    """Lỗi dùng Qwen web; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""
    het_luot = False


class QwenHetLuot(QwenWebError):
    """Qwen báo hết lượt / đạt giới hạn: nghỉ Qwen một lúc, nơi gọi chuyển sang nguồn khác."""
    het_luot = True


class QwenTaiLenHong(QwenWebError):
    """Qwen không nhận file tải lên (lỗi phía Qwen / mạng tới máy chủ lưu file, không phải giao diện): nghỉ gửi file `NGHI_SAU_TAI_LEN_HONG` giây. `tam_nghi`: nơi gọi
    (đọc chữ trên hình) chuyển ngay sang nơi khác thay vì thử lại Qwen."""
    tam_nghi = True


class QwenCuocKhongDung(QwenWebError):
    """Cuộc trò chuyện cũ không dùng tiếp được (đầy, đã xoá, không có ô chọn file): người gọi bỏ nó và hỏi lại ĐÚNG MỘT lần trong cuộc mới."""


class QwenBan(QwenWebError):
    """Máy chủ Qwen báo quá tải thay cho câu trả lời (lỗi AI web #83): lỗi thoáng qua phía Qwen, nơi gọi thử lại / chuyển AI kế. Câu báo có "đang bận" nên bảng lỗi
    AI web không ghi (sửa code không giúp được)."""


# Đo thật 24/11/2026 (lỗi AI web #83, gắn nhãn cảm xúc): thay cho câu trả lời, trang hiện "Oops! There was an issue connecting to Qwen3.8-Omni-Flash. The service is
# currently experiencing high demand. Please try again later." và đứng yên; code cũ chờ đủ 60 giây rồi báo nhầm "sai định dạng" (trích chính lời nhờ). Lần thử lại ngay
# sau đó trả đủ 120/120 dòng. Chỉ tìm trong phần SAU lời nhờ (dữ liệu phụ đề trong lời nhờ có thể có câu giống vậy). Các dạng ngoài câu tiếng Anh đã thấy là đoán.
_QUA_TAI_RE = re.compile(r"issue connecting to|experiencing high demand|service is (?:currently )?(?:busy|unavailable|overloaded)|please try again later|"
                         r"服务(?:器)?繁忙|请稍后(?:再)?(?:试|重试)|máy chủ (?:đang )?(?:bận|quá tải)", re.I)
QUA_TAI_YEN = 3.0          # giây chữ đứng yên mới kết luận là thông báo quá tải (không phải chữ đang hiện dần)


def _qua_tai(cur: str, prompt: str) -> "QwenBan | None":
    """Lỗi `QwenBan` nếu phần chữ SAU lời nhờ là thông báo quá tải của Qwen, không thì None."""
    phan = grok_web.phan_sau_loi_nho(cur, prompt)
    if not phan or not _QUA_TAI_RE.search(phan):
        return None
    return QwenBan(f"{LABEL} đang bận: máy chủ Qwen báo quá tải (“{' '.join(phan.split())[:160]}”), hãy thử lại sau.")


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Qwen web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    for k in [k for k, v in cfg.items() if v is None]:
        cfg.pop(k)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Qwen web")


def da_dang_nhap() -> bool:
    """Đã kiểm tra thấy phiên đăng nhập Qwen ở máy này (chỉ đọc cấu hình, không mở trình duyệt)."""
    return bool(_read_config().get("logged_in_at"))


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


def get_last_session_url() -> str:
    u = str(_read_config().get("last_session_url") or "")
    return u if CUOC_RE.match(u) else ""


def set_last_session_url(url: str) -> None:
    if CUOC_RE.match(url or ""):
        _update_config(last_session_url=url)


def clear_last_session_url() -> None:
    _update_config(last_session_url=None)


def _het_luot() -> QwenHetLuot:
    try:
        _update_config(het_luot_den=time.time() + NGHI_SAU_HET_LUOT, het_luot_luc=time.strftime("%Y-%m-%dT%H:%M:%S"))
    except Exception:
        pass
    return QwenHetLuot(f"{LABEL} báo hết lượt hoặc giới hạn sử dụng.")


def con_lai_het_luot() -> int:
    try:
        return max(0, int(float(_read_config().get("het_luot_den") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def dang_het_luot() -> bool:
    return con_lai_het_luot() > 0


def san_sang() -> bool:
    """Qwen dùng thay Grok được ngay (đọc chữ trên hình, nghe âm thanh: đều GỬI FILE): đã đăng nhập, không đang nghỉ vì hết lượt, không đang nghỉ vì tải file lên hỏng.
    Dịch chữ không dùng hàm này (`dich._web_khac_san_sang`). Tra lúc gọi để test chặn được."""
    return da_dang_nhap() and not dang_het_luot() and not dang_hong_tai_len()


def _xoa_het_luot() -> None:
    if _read_config().get("het_luot_den"):
        _update_config(het_luot_den=None, het_luot_luc=None)


def _tai_len_hong(loi: str) -> QwenTaiLenHong:
    """Ghi lần tải lên hỏng (nghỉ gửi file) và trả lỗi để ném."""
    phut = max(1, NGHI_SAU_TAI_LEN_HONG // 60)
    try:
        _update_config(tai_len_hong_den=time.time() + NGHI_SAU_TAI_LEN_HONG, tai_len_hong_luc=time.strftime("%Y-%m-%dT%H:%M:%S"), tai_len_hong_loi=loi[:160])
    except Exception:
        pass
    return QwenTaiLenHong(f"{LABEL} từ chối file tải lên: {loi[:160]} Tạm ngưng gửi file cho {LABEL} {phut} phút (lỗi phía Qwen hoặc mạng tới máy chủ lưu file; "
                          f"dịch chữ bằng {LABEL} vẫn dùng được).")


def con_lai_tai_len_hong() -> int:
    try:
        return max(0, int(float(_read_config().get("tai_len_hong_den") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def dang_hong_tai_len() -> bool:
    return con_lai_tai_len_hong() > 0


def xoa_tai_len_hong() -> None:
    """Bỏ thời gian nghỉ gửi file (tải lên vừa thành công, hoặc người dùng bấm thử lại ngay)."""
    if _read_config().get("tai_len_hong_den"):
        _update_config(tai_len_hong_den=None, tai_len_hong_luc=None, tai_len_hong_loi=None)


def _kiem_nghi_tai_len() -> None:
    """Đang nghỉ gửi file thì báo NGAY (không mở trang, không chờ 60 giây thẻ file rồi mới hỏng). Câu báo có "đang nghỉ" nên bảng lỗi AI web không ghi lại (lần hỏng thật đã ghi)."""
    con = con_lai_tai_len_hong()
    if con > 0:
        cfg = _read_config()
        luc = str(cfg.get("tai_len_hong_luc") or "")[11:16]
        raise QwenTaiLenHong(f"{LABEL} đang nghỉ gửi file thêm khoảng {max(1, con // 60)} phút vì lần tải lên{' lúc ' + luc if luc else ''} bị từ chối "
                             f"(“{str(cfg.get('tai_len_hong_loi') or 'Upload failed')[:100]}”).")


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
        "phien_cu": bool(get_last_session_url()),
        "het_luot_con": con_lai_het_luot(),
        "het_luot_luc": str(cfg.get("het_luot_luc") or ""),
        "tai_len_hong_con": con_lai_tai_len_hong(),
        "tai_len_hong_luc": str(cfg.get("tai_len_hong_luc") or ""),
        "tai_len_hong_loi": str(cfg.get("tai_len_hong_loi") or ""),
    }


# ---------------------------------------------------------------- điều khiển trang

_STATE_SCRIPT = """(() => {
  const text = ((document.body && document.body.innerText) || '').slice(0, 4000);
  const btn = [...document.querySelectorAll('button, [role=button], a')].map((b) => (b.getAttribute('aria-label') || b.innerText || '').trim());
  const editors = [...document.querySelectorAll(__INPUT__)].filter((e) => e.offsetParent !== null);
  return JSON.stringify({
    host: location.hostname, path: location.pathname,
    input: editors.length > 0,
    login_cta: btn.some((t) => /^(đăng nhập|sign in|log in|login|đăng ký|sign up)$/i.test(t)) || /confirm your age/i.test(text.slice(0, 600)),
    files: [...document.querySelectorAll('input[type=file]')].map((i) => ({accept: i.accept, multiple: i.multiple})),
  });
})()"""

# Thẻ đính kèm: đếm các nút trang khớp ATTACH_SELECTOR và các dấu hiệu "đang tải" khớp BUSY_SELECTOR (không đếm chính ô chọn file). Dùng so với MỨC NỀN trước khi đính, nên chỉ cần số đếm TĂNG khi
# có file (không cần biết đúng tên lớp của Qwen). Nút Gửi: bật hay không.
_DINH_KEM_SCRIPT = """(() => {
  const vis = (e) => e.offsetParent !== null && !(e.tagName === 'INPUT' && e.type === 'file');
  const n = [...document.querySelectorAll(__ATTACH__)].filter(vis).length;
  const busy = [...document.querySelectorAll(__BUSY__)].filter(vis).length;
  const send = [...document.querySelectorAll(__SEND__)].find((b) => b.offsetParent !== null);
  const loi = [...document.querySelectorAll(__TOAST__)].map((e) => (e.innerText || '').trim()).find((t) => t) || '';
  const chipLoi = [...document.querySelectorAll(__ATTACH__)].filter((e) => /error|fail/i.test((e.className || '').toString()) || e.querySelector('[class*="error" i], [class*="fail" i]')).length;
  return JSON.stringify({n: n, busy: busy, loi: loi.slice(0, 200), chip_loi: chipLoi, send: send ? !(send.disabled || send.getAttribute('aria-disabled') === 'true' || /disabled/i.test(send.className || '')) : null});
})()"""

_BAM_GUI_SCRIPT = """(() => { const b = [...document.querySelectorAll(__SEND__)].find((x) => x.offsetParent !== null); if (!b) return false; b.click(); return true; })()"""


def _js(template: str) -> str:
    return (template.replace("__INPUT__", json.dumps(INPUT_SELECTOR)).replace("__SEND__", json.dumps(SEND_SELECTOR))
            .replace("__ATTACH__", json.dumps(ATTACH_SELECTOR)).replace("__BUSY__", json.dumps(BUSY_SELECTOR)).replace("__TOAST__", json.dumps(TOAST_LOI_SELECTOR)))


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def signed_in(st: dict) -> bool:
    """Đã đăng nhập: có ô nhập và trang không còn mời đăng nhập (khách thì có nút "Log in" và bị hỏi năm sinh)."""
    return bool(st.get("input")) and not st.get("login_cta")


def _close_session() -> None:
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc; mở cửa sổ ngoài màn hình nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not chat_web._alive(_session)):
        _close_session()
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


def _open(cdp, sid, url: str = URL) -> dict:
    """Mở chat.qwen.ai (hoặc một cuộc trò chuyện) và chờ ô nhập. Trang vẫn mời đăng nhập quá `LOGIN_CHO` giây thì báo chưa đăng nhập."""
    cdp.call("Page.navigate", {"url": url}, session=sid, timeout=PAGE_TIMEOUT)
    t0 = time.time()
    st: dict = {}
    while time.time() - t0 < READY_TIMEOUT:
        st = _state(cdp, sid)
        if signed_in(st):
            return st
        if st.get("login_cta") and time.time() - t0 > LOGIN_CHO:
            break
        time.sleep(0.5)
    if st.get("login_cta"):
        raise QwenWebError(f"Chưa đăng nhập {LABEL} hoặc phiên đã hết hạn: hãy bấm Đăng nhập {LABEL} ở trang AI dịch (khách không đính file được).")
    raise QwenWebError(f"Không thấy ô nhập của {LABEL}: giao diện trang có thể đã đổi (chỉnh QWEN_INPUT_SELECTOR) hoặc trang đang đòi xác minh.")


def _lay_url_cuoc(cdp, sid) -> str:
    try:
        u = str(chat_web._eval(cdp, sid, "location.href") or "")
    except Exception:
        return ""
    return u if CUOC_RE.match(u) else ""


def _thu_mo_cuoc_cu(cdp, sid, url: str) -> bool:
    """Mở cuộc `url`; dùng tiếp được thì True. Không (đã xoá, bị đẩy về trang gốc, không có ô chọn file) thì mở trang gốc (cuộc MỚI), xoá link đã nhớ và False.
    Trang gốc cũng lỗi (chưa đăng nhập...) thì ném lỗi thật và GIỮ link cũ. Cùng cách với `grok_web._thu_mo_cuoc_cu`."""
    try:
        _open(cdp, sid, url)
        if grok_web._cuoc_dung_duoc(cdp, sid, url):
            grok_web._cho_lich_su(cdp, sid)
            return True
    except QwenWebError:
        pass
    _open(cdp, sid)
    clear_last_session_url()
    return False


def _mo_cuoc(cdp, sid, moi: bool = False) -> bool:
    """Mở cuộc trò chuyện đã dùng lần trước (nếu có, không bắt buộc `moi`) rồi trả True; không thì mở trang gốc (cuộc MỚI) và trả False. Dùng lại một cuộc để khỏi để lại một cuộc cho mỗi lần hỏi."""
    muc_tieu = "" if moi else get_last_session_url()
    if muc_tieu:
        return _thu_mo_cuoc_cu(cdp, sid, muc_tieu)
    _open(cdp, sid)
    return False


@theo_doi("qwen", "kiểm tra kết nối")
def check() -> dict:
    """Kiểm tra không gửi gì: mở trang, xác nhận đã đăng nhập và thấy ô nhập. Thành công thì ghi `logged_in_at`. Trả {ok, ms, files}: kiểu file ô chọn file nhận (accept) giúp biết Qwen có nhận mp3 không."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise QwenWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        st = _open(cdp, sid)
        if _session is not None:
            _session["used"] = time.time()
    except QwenWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = QwenWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000), "files": st.get("files") or []}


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
        _set_login("waiting", f"Hãy đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), xong thì ĐÓNG cửa sổ đó để hoàn tất.")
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
            _open(cdp, sid)
            ok, why = True, ""
        except QwenWebError as e:
            ok, why = False, str(e)
        _close_session()
        if not ok:
            _set_login("failed", f"Chưa thấy phiên đăng nhập {LABEL}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại. ({why})")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _set_last(True)               # trang đã vào được sau khi đăng nhập lại: bỏ "Lần gần nhất lỗi" cũ (lỗi AI web #59)
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra để xem trang có nhận file không.")
    except (QwenWebError, chat_web.WebChatError) as e:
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


# ---------------------------------------------------------------- đính file, gửi, đọc trả lời (dùng chung cho đọc chữ và nghe âm thanh)

def _doc_dinh_kem(cdp, sid) -> dict:
    """{n: số thẻ đính kèm, busy: số dấu "đang tải", loi: chữ thông báo lỗi đang hiện của trang ('' nếu không), chip_loi: số thẻ ở trạng thái lỗi, send: nút Gửi bật?}."""
    try:
        st = json.loads(chat_web._eval(cdp, sid, _js(_DINH_KEM_SCRIPT)))
    except Exception:
        st = {}
    st = st if isinstance(st, dict) else {}
    return {"n": int(st.get("n") or 0), "busy": int(st.get("busy") or 0), "loi": str(st.get("loi") or ""), "chip_loi": int(st.get("chip_loi") or 0), "send": st.get("send")}


def _do_dinh_kem(cdp, sid) -> tuple:
    """(số thẻ đính kèm, số dấu "đang tải", nút Gửi bật?) của trang: dùng làm MỨC NỀN trước khi đính."""
    d = _doc_dinh_kem(cdp, sid)
    return d["n"], d["busy"], d["send"]


def _toa_do(cdp, sid, bieu_thuc_js: str):
    """Tâm (x, y) của phần tử mà `bieu_thuc_js` trả về (chưa có/không thấy thì None)."""
    try:
        r = json.loads(chat_web._eval(cdp, sid, "(() => { const e = " + bieu_thuc_js + "; if (!e) return null; const b = e.getBoundingClientRect(); "
                                                 "if (!b.width) return null; return JSON.stringify([b.x + b.width / 2, b.y + b.height / 2]); })()"))
        return float(r[0]), float(r[1])
    except Exception:
        return None


def _bam_that(cdp, sid, bieu_thuc_js: str) -> bool:
    """Bấm CHUỘT THẬT (sự kiện DevTools) vào phần tử: Qwen chỉ mở hộp chọn file với thao tác người dùng thật, `.click()` bằng JS thì không."""
    p = _toa_do(cdp, sid, bieu_thuc_js)
    if p is None:
        return False
    for t in ("mouseMoved", "mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent", {"type": t, "x": p[0], "y": p[1], "button": "left", "buttons": 1 if t == "mousePressed" else 0, "clickCount": 1}, session=sid)
        time.sleep(0.08)
    return True


def _chon_file(cdp, sid, paths: list) -> bool:
    """Đính `paths` bằng đúng đường của người dùng: menu "Select Mode" → "Upload attachment" → hộp chọn file (bị chặn bằng DevTools, nhét file vào ô của nó). Trả True nếu đã nhét file.
    Thử tối đa hai lần (menu đôi khi chưa kịp mở); không được thì False (người gọi báo lỗi rõ)."""
    cdp.call("Page.setInterceptFileChooserDialog", {"enabled": True}, session=sid)
    try:
        for _lan in range(2):
            cdp.xoa_su_kien("Page.fileChooserOpened")                          # không nhầm với hộp chọn file của lần trước
            if not _bam_that(cdp, sid, "document.querySelector(" + json.dumps(MENU_SELECTOR) + ")"):
                time.sleep(1.0)
                continue
            time.sleep(1.0)
            muc = "[...document.querySelectorAll('.qwen-chat-v2-dropdown-menu-item, [role=menuitem]')].find((e) => /" + MUC_TAI_LEN_RE + "/i.test(e.innerText || ''))"
            if _bam_that(cdp, sid, muc):
                ket_qua = cdp.cho_su_kien("Page.fileChooserOpened", 8.0)
                if ket_qua and ket_qua.get("backendNodeId"):
                    cdp.call("DOM.setFileInputFiles", {"files": paths, "backendNodeId": ket_qua["backendNodeId"]}, session=sid)
                    return True
            for t in ("keyDown", "keyUp"):                                      # đóng menu rồi thử lại
                cdp.call("Input.dispatchKeyEvent", {"type": t, "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27}, session=sid)
            time.sleep(0.5)
        return False
    finally:
        try:
            cdp.call("Page.setInterceptFileChooserDialog", {"enabled": False}, session=sid)
        except Exception:
            pass


# ---------------------------------------------------------------- ghi yêu cầu mạng lúc tải file lên (chẩn đoán lỗi AI web #55, #58)
# "Upload failed. Please try again after your network connection is restored." (#55 20/11, #58 21/11/2026, cùng video 31 phút): CẢ HAI lần, lần tải TRỌN file đầu tiên
# lên được, rồi các lần tải sau (nghe bù, cả ở cuộc MỚI) hỏng sau ~60 giây chờ thẻ file, trong khi chat chữ vẫn chạy. Câu báo của trang không nói bước nào hỏng (xin
# quyền tải lên ở máy chủ Qwen, hay gửi file sang máy chủ lưu file), nên trong lúc chờ thẻ file ta bật miền Network của DevTools cho tab này và gắn bản tóm tắt vào lỗi
# (`chan_doan`, hiện ở dòng "Chẩn đoán" của bảng lỗi AI web). RIÊNG TƯ: chỉ giữ phương thức, TÊN MÁY CHỦ, mã trạng thái / lỗi mạng và thời gian; đường dẫn chỉ giữ cho
# máy chủ của Qwen (tên API, đoạn giống mã thay bằng *); KHÔNG BAO GIỜ giữ chuỗi truy vấn (link tải lên đã ký chứa khoá tạm). Nội dung phản hồi chỉ đọc khi phản hồi
# là lỗi (mã >= 400, hoặc API tải file của Qwen trả `success: false`), và chỉ lấy các trường mã / câu báo lỗi.
MANG_LOAI_GIU = ("XHR", "Fetch", "Preflight", "Other", "")    # loại yêu cầu của DevTools được ghi (bỏ ảnh, script, font... của trang)
MANG_YEU_CAU_TOI_DA = 300
MANG_DONG_TOI_DA = 10          # số dòng (sau khi gộp yêu cầu giống nhau) trong bản tóm tắt
MANG_THAN_TOI_DA = 64 * 1024   # nội dung phản hồi lỗi dài hơn thì không đọc
_MANG_DOAN_MA = re.compile(r"^(?=.*\d)[0-9A-Za-z_-]{12,}$|^\d{4,}$|^[0-9a-f-]{16,}$|^.{41,}$", re.I)
_MANG_API_FILE = re.compile(r"file|sts|upload|oss", re.I)
_MANG_CHUOI_DAI = re.compile(r"[A-Za-z0-9+/_.-]{24,}")       # chuỗi liền dài giống khoá / mã ký trong câu báo lỗi: che (không gồm "=" để "token=" còn đọc được)
_MANG_TRUONG_LOI = ("code", "error_code", "errorCode", "message", "msg", "details", "detail", "error", "reason")
_MANG_XML_LOI = re.compile(r"<(Code|Message)>([^<]{1,200})</\1>")


def _may_chu_qwen(host: str) -> bool:
    return host == "qwen.ai" or host.endswith(".qwen.ai")


def _gon_url(url: str) -> str:
    """Tên máy chủ (thêm đường dẫn đã che mã nếu là máy chủ của Qwen), KHÔNG BAO GIỜ có chuỗi truy vấn. '' nếu không phải http(s) (data:, blob:...)."""
    try:
        p = urllib.parse.urlsplit(url)
        host = (p.hostname or "").lower()
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not host:
        return ""
    if not _may_chu_qwen(host):
        return host
    doan = ["*" if _MANG_DOAN_MA.match(d) else d for d in p.path.split("/") if d]
    return (host + ("/" + "/".join(doan) if doan else ""))[:90]


def _tom_tat_than_loi(than: str, chi_khi_that_bai: bool) -> str:
    """Các trường mã / câu báo lỗi trong nội dung phản hồi (JSON của Qwen, XML của máy chủ lưu file), chuỗi dài giống khoá bị che.
    `chi_khi_that_bai`: phản hồi mã 200 thì chỉ báo khi JSON có `success: false` (phản hồi thành công của API tải file chứa khoá tạm: không lấy gì từ nó)."""
    than = (than or "").strip()
    phan: list = []
    if than[:1] == "{":
        try:
            obj = json.loads(than)
        except ValueError:
            obj = None
        if not isinstance(obj, dict) or (chi_khi_that_bai and obj.get("success") is not False):
            return ""
        lop = [obj] + [obj[k] for k in ("data", "error") if isinstance(obj.get(k), dict)]
        for d in lop:
            for k in _MANG_TRUONG_LOI:
                v = d.get(k)
                if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v).strip():
                    phan.append(f"{k}={' '.join(str(v).split())[:100]}")
    elif than[:1] == "<" and not chi_khi_that_bai:
        phan = [f"{k}={' '.join(v.split())[:100]}" for k, v in _MANG_XML_LOI.findall(than)]
    return _MANG_CHUOI_DAI.sub("…", ", ".join(dict.fromkeys(phan)))[:240]


class _GhiMang:
    """Ghi các yêu cầu mạng của MỘT tab trong lúc tải file lên Qwen (xem chú thích ở trên). Mọi lỗi của việc ghi đều bị bỏ qua: không bao giờ làm hỏng việc tải lên."""

    def __init__(self, cdp, sid):
        self.cdp, self.sid = cdp, sid
        self.bat_duoc = False
        self.yc: dict = {}                     # requestId -> {pt, url, t0, t1, thay, ma, xong, loi, huy, chan}

    def bat(self) -> None:
        if not callable(getattr(self.cdp, "lay_su_kien", None)):
            return
        try:
            self.cdp.call("Network.enable", {"maxResourceBufferSize": 256 * 1024, "maxTotalBufferSize": 2 * 1024 * 1024}, session=self.sid, timeout=10)
            self.cdp.lay_su_kien("Network.")    # bỏ sự kiện cũ còn sót (miền này từng được bật)
            self.bat_duoc = True
        except Exception:
            self.bat_duoc = False

    def gom(self) -> None:
        """Lấy các sự kiện Network đã đến (gọi đều tay: bộ nhớ sự kiện của kết nối có giới hạn)."""
        if not self.bat_duoc:
            return
        try:
            ds = self.cdp.lay_su_kien("Network.")
        except Exception:
            return
        for m in ds if isinstance(ds, list) else []:
            if isinstance(m, dict) and m.get("sessionId") in (None, self.sid):
                try:
                    self._nhan(str(m.get("method") or ""), m.get("params") or {})
                except Exception:
                    pass

    def _nhan(self, method: str, p: dict) -> None:
        ma = p.get("requestId")
        if not ma:
            return
        r = self.yc.get(ma)
        if method == "Network.requestWillBeSent":
            req = p.get("request") or {}
            url = _gon_url(str(req.get("url") or ""))
            if not url or str(p.get("type") or "") not in MANG_LOAI_GIU or (r is None and len(self.yc) >= MANG_YEU_CAU_TOI_DA):
                return
            self.yc[ma] = {"pt": str(req.get("method") or "GET").upper()[:8], "url": url, "t0": p.get("timestamp"), "thay": time.time()}   # chuyển hướng: cùng mã, ghi đè
        elif r is None:
            return
        elif method == "Network.responseReceived":
            r["ma"] = int((p.get("response") or {}).get("status") or 0)
        elif method == "Network.loadingFinished":
            r.update(t1=p.get("timestamp"), xong=True)
        elif method == "Network.loadingFailed":
            cors = (p.get("corsErrorStatus") or {}).get("corsError")
            r.update(t1=p.get("timestamp"), loi=str(p.get("errorText") or "lỗi mạng")[:60], huy=bool(p.get("canceled")), chan=str(p.get("blockedReason") or cors or "")[:40])

    def _than_loi(self, ma: str, r: dict) -> str:
        trang_thai = int(r.get("ma") or 0)
        that_bai = trang_thai >= 400
        if not r.get("xong") or not (that_bai or (trang_thai < 300 and _MANG_API_FILE.search(r["url"]) and _may_chu_qwen(r["url"].split("/", 1)[0]))):
            return ""
        try:
            kq = self.cdp.call("Network.getResponseBody", {"requestId": ma}, session=self.sid, timeout=10)
        except Exception:
            return ""
        than = kq.get("body") if isinstance(kq, dict) and not kq.get("base64Encoded") else None
        if not isinstance(than, str) or len(than) > MANG_THAN_TOI_DA:
            return ""
        return _tom_tat_than_loi(than, chi_khi_that_bai=not that_bai)

    def _ket_qua(self, r: dict) -> tuple:
        """(chữ kết quả, là dấu hiệu hỏng?) của một yêu cầu."""
        if r.get("loi"):
            if r.get("chan"):
                return f"bị chặn ({r['chan']}, {r['loi']})", True
            return (f"bị trang huỷ ({r['loi']})" if r.get("huy") else f"lỗi {r['loi']}"), True
        if r.get("xong"):
            trang_thai = int(r.get("ma") or 0)
            return str(trang_thai or "không có mã"), trang_thai >= 400 or trang_thai == 0
        if "ma" in r:
            return f"{r['ma']}, chưa nhận xong", True
        return "chưa xong", True

    def tom_tat(self) -> str:
        """Một dòng tóm tắt (yêu cầu hỏng / chưa xong đứng trước), '' nếu không ghi được gì."""
        self.gom()
        if not self.bat_duoc:
            return ""
        if not self.yc:
            return "Yêu cầu mạng lúc tải file lên: không có yêu cầu nào của trang (trang chưa gửi file đi đâu)."
        nhom: dict = {}
        for ma, r in list(self.yc.items()):
            kq, hong = self._ket_qua(r)
            try:
                giay = float(r["t1"]) - float(r["t0"]) if r.get("t1") is not None and r.get("t0") is not None else (None if r.get("xong") else time.time() - float(r["thay"]))
            except (TypeError, ValueError):
                giay = None
            khoa = (r["pt"], r["url"], kq)
            g = nhom.setdefault(khoa, {"n": 0, "giay": 0.0, "hong": hong, "than": ""})
            g["n"] += 1
            g["giay"] = max(g["giay"], giay or 0.0)
            if not g["than"]:
                g["than"] = self._than_loi(ma, r)
        dong = []
        for (pt, url, kq), g in sorted(nhom.items(), key=lambda kv: not kv[1]["hong"]):     # sắp ổn định: hỏng trước, còn lại theo thứ tự đến
            s = f"{pt} {url} → {kq}"
            if g["giay"] >= 1.5:
                s += f" sau {g['giay']:.0f} giây"
            if g["n"] > 1:
                s += f" (x{g['n']})"
            if g["than"]:
                s += f" [{g['than']}]"
            dong.append(s)
        thua = len(dong) - MANG_DONG_TOI_DA
        dong = dong[:MANG_DONG_TOI_DA] + ([f"... và {thua} dòng khác"] if thua > 0 else [])
        return ("Yêu cầu mạng lúc tải file lên: " + "; ".join(dong))[:1200]

    def tat(self) -> None:
        if not self.bat_duoc:
            return
        self.bat_duoc = False
        for lenh in (lambda: self.cdp.call("Network.disable", session=self.sid, timeout=10), lambda: self.cdp.lay_su_kien("Network.")):
            try:
                lenh()
            except Exception:
                pass


def _dinh_va_gui(cdp, sid, paths: list, prompt: str, kiem_tra_huy, han_tai_len: float, dung_lai: bool, bao=None) -> str:
    """Đính `paths` vào ô chọn file, chờ lên xong, gõ `(mã)\\nprompt` rồi gửi. Trả MÃ của lượt (chỉ đọc chữ sau tin chứa mã, không nhầm với lịch sử của cuộc cũ).
    Cuộc cũ không đính được file: `QwenCuocKhongDung` (người gọi mở cuộc mới và hỏi lại một lần)."""
    bao = bao or (lambda _t: None)
    for pth in paths:                                                          # file rỗng: Qwen không báo gì và không hiện thẻ, nên chặn từ trước thay vì chờ vô ích
        try:
            rong = os.path.getsize(pth) <= 0
        except OSError:
            rong = False
        if rong:
            raise QwenWebError(f"File gửi cho {LABEL} bị rỗng ({os.path.basename(pth)}), không có gì để tải lên.")
    d0 = _doc_dinh_kem(cdp, sid)
    n0, busy0, loi0 = d0["n"], d0["busy"], d0["loi"]
    ghi = _GhiMang(cdp, sid)
    ghi.bat()                                                                  # TRƯỚC khi chọn file: trang xin quyền tải lên ngay khi nhận file
    try:
        if not _chon_file(cdp, sid, paths):
            if dung_lai:
                raise QwenCuocKhongDung("không đính được file vào cuộc trò chuyện cũ (có thể đã bị xoá)")
            raise QwenWebError(f"Không đính được file vào {LABEL}: menu \"Upload attachment\" không mở hộp chọn file (chưa đăng nhập hoặc giao diện đã đổi: chỉnh QWEN_MENU_SELECTOR).")
        try:
            _cho_the_file(cdp, sid, len(paths), n0, busy0, loi0, kiem_tra_huy, han_tai_len, bao, ghi)
        except QwenWebError as e:                                              # file đã chọn mà không lên được: kèm các yêu cầu mạng để biết bước nào hỏng (#55, #58)
            try:
                e.chan_doan = ghi.tom_tat()
            except Exception:
                pass
            raise
    finally:
        ghi.tat()
    xoa_tai_len_hong()                                                         # tải lên được: hết nghỉ (người dùng bấm thử tay, hoặc hết giờ nghỉ rồi thử lại)
    return _go_va_gui(cdp, sid, prompt)


def _cho_the_file(cdp, sid, so_file: int, n0: int, busy0: int, loi0: str, kiem_tra_huy, han_tai_len: float, bao, ghi: _GhiMang) -> None:
    """Chờ thẻ file đủ `so_file` (so với mức nền `n0`/`busy0`) và hết dấu đang tải; trang báo lỗi tải lên thì ném lỗi rõ."""
    bao("đang tải file lên Qwen (Qwen xử lý khá lâu, đợi xong mới hỏi)...")
    t0, yen, t_bao = time.time(), 0, time.time()
    while time.time() - t0 < han_tai_len:
        if kiem_tra_huy:
            kiem_tra_huy()
        d = _doc_dinh_kem(cdp, sid)
        ghi.gom()
        n, busy = d["n"], d["busy"]
        if d["loi"] and d["loi"] != loi0:                                      # thông báo đỏ của trang (ví dụ định dạng file không được hỗ trợ): nêu nguyên văn, không gửi tin
            if _TAI_LEN_HONG_RE.search(d["loi"]):                              # "Upload failed..." (lỗi #55): nghỉ gửi file, các lần sau bỏ qua Qwen ngay
                raise _tai_len_hong(d["loi"])
            raise QwenWebError(f"{LABEL} từ chối file tải lên: {d['loi'][:160]}")
        if d["chip_loi"]:                                                      # thẻ file đỏ mà không có thông báo mới: cũng là tải lên hỏng
            raise _tai_len_hong("thẻ file ở trạng thái lỗi (báo lỗi khi tải file lên).")
        if time.time() - t_bao >= DINH_KEM_BAO_TIEN:
            t_bao = time.time()
            bao(f"đang tải file lên Qwen ({int(time.time() - t0)} giây, đợi xong mới hỏi)...")
        if n - n0 >= so_file and busy <= busy0:
            yen += 1
            if yen >= DINH_KEM_YEN:
                return
        else:
            yen = 0
            if n <= n0 and time.time() - t0 > DINH_KEM_KHONG_THAY:
                raise QwenWebError(f"{LABEL} không hiện file vừa đính (không nhận định dạng này, chưa đăng nhập hoặc giao diện đã đổi: chỉnh QWEN_ATTACH_SELECTOR).")
        time.sleep(1.0)
    raise QwenWebError(f"{LABEL} chưa tải xong file sau {int(han_tai_len)} giây (file quá lớn, mạng chậm hoặc bị từ chối), nên chưa gửi câu hỏi.")


def _go_va_gui(cdp, sid, prompt: str) -> str:
    """Gõ `(mã)\\nprompt` vào ô nhập rồi gửi (Enter, không được thì bấm nút Gửi); trả MÃ của lượt khi tin đã hiện trên trang."""
    chat_web._eval(cdp, sid, _js("(() => { const e = [...document.querySelectorAll(__INPUT__)].find((x) => x.offsetParent !== null); if (e) e.focus(); return !!e; })()"))
    ma = grok_web._ma_luot()
    cdp.call("Input.insertText", {"text": f"({ma})\n{prompt}"}, session=sid, timeout=30)
    time.sleep(0.8)
    chat_web._press_enter(cdp, sid)
    t1 = time.time()
    while time.time() - t1 < 8.0:                                              # tin đã gửi: mã của lượt hiện trên trang
        if ma in (chat_web._eval(cdp, sid, "document.body.innerText") or ""):
            return ma
        time.sleep(0.5)
    chat_web._eval(cdp, sid, _js(_BAM_GUI_SCRIPT))                             # Enter không gửi (trang đổi cách gửi): bấm nút Gửi
    t2 = time.time()
    while time.time() - t2 < 8.0:
        if ma in (chat_web._eval(cdp, sid, "document.body.innerText") or ""):
            return ma
        time.sleep(0.5)
    raise QwenWebError(f"{LABEL} không gửi được tin (Enter và nút Gửi đều không có tác dụng): chỉnh QWEN_SEND_SELECTOR.")


def _ket_thuc_lan_hoi(cdp, sid) -> None:
    """Hỏi được: ghi nhận, bỏ thời gian nghỉ và nhớ cuộc trò chuyện hiện tại cho lần sau."""
    _set_last(True)
    _xoa_het_luot()
    if _session is not None:
        _session["used"] = time.time()
    u = _lay_url_cuoc(cdp, sid)
    if u:
        set_last_session_url(u)


def _chay_hoi(ham, *a, **kw):
    """Khung chung: giữ khoá trình duyệt, mở cuộc cũ (hoặc mới), gọi `ham(cdp, sid, dung_lai, *a, **kw)`; cuộc cũ không dùng được thì hỏi lại ĐÚNG MỘT lần trong cuộc mới.
    Lỗi trình duyệt lạ thành QwenWebError; lỗi huỷ (RuntimeError thường) đi thẳng lên."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise QwenWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        dung_lai = _mo_cuoc(cdp, sid)
        try:
            return ham(cdp, sid, dung_lai, *a, **kw)
        except QwenCuocKhongDung:
            if not dung_lai:
                raise
            clear_last_session_url()
            _mo_cuoc(cdp, sid, moi=True)
            return ham(cdp, sid, False, *a, **kw)
    except QwenWebError as e:
        _set_last(False, str(e))
        raise
    except RuntimeError:
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = QwenWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()


# ---------------------------------------------------------------- hỏi bằng CHỮ: AI dịch dự phòng (20/11/2026)
# Người dùng (20/11/2026): dịch theo thứ tự ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen (xem `dich.trinh_web_san_sang`). Cùng khung `_chay_hoi` với đọc chữ / nghe.
CHU_TRA_LOI = 300          # giây chờ câu trả lời mặc định
CHU_SAI_DINH_DANG = 60     # trang đã trả lời (chữ đứng yên chừng này giây) mà `done` vẫn chưa nhận: bỏ, báo sai định dạng
# Qwen CHƯA viết chữ nào (trang chỉ có tin vừa gửi) thì chờ tới chừng này giây mới báo "không phản hồi". Lỗi AI web #97 (25/11/2026): báo sau 60 giây, lần thử lại
# 18 giây sau bị Qwen trả "The chat is in progress!", tức máy chủ còn đang xử lý tin trước (lúc Qwen quá tải), nên bỏ sớm làm hỏng cả hai lượt.
CHU_CHO_BAT_DAU = 150


def dich_bat() -> bool:
    """Công tắc "dùng Qwen để dịch khi các AI đứng trước lỗi" (mặc định bật)."""
    return _read_config().get("dich") is not False


def set_dich(on: bool) -> dict:
    _update_config(dich=bool(on))
    return status()


@theo_doi("qwen", "dịch")
def hoi_chu(prompt: str, done, timeout: float | None = None) -> str:
    """Gửi MỘT tin chữ, chờ tới khi `done(chữ sau mã)` nhận và chữ đứng yên, rồi trả chữ đó (còn phần sau mã của chính tin vừa gửi: người gọi chỉ đọc các dòng
    đúng định dạng). Lỗi là QwenWebError (hết lượt là QwenHetLuot)."""
    return _chay_hoi(_hoi_chu_trong_trang, prompt, done, int(timeout or CHU_TRA_LOI))


def _hoi_chu_trong_trang(cdp, sid, dung_lai: bool, prompt: str, done, han: int) -> str:
    ma = _go_va_gui(cdp, sid, prompt)
    t_send, last, changed = time.time(), "", time.time()
    while time.time() - t_send < han:
        time.sleep(1.0)
        cur = grok_web._sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        now = time.time()
        if cur != last:
            last, changed = cur, now
            continue
        yen, xong = now - changed, done(cur)
        if xong and yen >= 2.0:
            _ket_thuc_lan_hoi(cdp, sid)
            return cur
        if not xong and now - t_send > 10 and _GIOI_HAN_RE.search(cur):         # chỉ khi chưa có câu trả lời: bản dịch có thể chứa chữ "giới hạn"
            raise _het_luot()
        if not xong and yen >= QUA_TAI_YEN:
            ban = _qua_tai(cur, prompt)                                          # lỗi #83: máy chủ Qwen quá tải, báo ngay thay vì chờ 60 giây rồi báo "sai định dạng"
            if ban is not None:
                raise ban
        if not xong and dung_lai and yen >= 5.0 and _CUOC_KHONG_DUNG.search(cur):
            raise QwenCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
        if cur and yen >= CHU_SAI_DINH_DANG:
            if yen < CHU_CHO_BAT_DAU and grok_web.chi_co_tin_gui(cur, prompt):
                continue                                                         # chưa viết gì: máy chủ có thể còn đang xử lý (lỗi #97), chờ thêm
            raise QwenWebError(grok_web.loi_khong_nhan(LABEL, cur, prompt, done, int(yen)))
    loi = f"{LABEL} không trả lời xong sau {han} giây."
    raise (QwenCuocKhongDung(loi) if dung_lai else QwenWebError(loi))


# ---------------------------------------------------------------- đọc chữ trên ảnh

@theo_doi("qwen", "đọc chữ trên hình")
def ocr_images(images: list, languages: str = "Chinese", counts: list | None = None, kiem_tra_huy=None) -> list:
    """Đọc chữ in trên các dải hình bằng Qwen (cùng ảnh xếp dải, cùng cách đánh số và cùng lời nhờ với `grok_web.ocr_images`, để thay nhau được). Dùng lại cuộc trò chuyện của lần trước.
    Trả một chuỗi cho MỖI DẢI (rỗng nếu không có chữ). Lỗi là QwenWebError (hết lượt là QwenHetLuot)."""
    if not images:
        return []
    counts = list(counts) if counts else [1] * len(images)
    if len(counts) != len(images):
        raise QwenWebError("Số dải của từng ảnh không khớp số ảnh.")
    if len(images) > OCR_IMAGES_MAX:
        raise QwenWebError(f"Chỉ gửi được tối đa {OCR_IMAGES_MAX} ảnh mỗi lần cho {LABEL}.")
    _kiem_nghi_tai_len()
    n = sum(counts)
    prompt = chat_web.ocr_prompt(len(images), counts, languages, reply=chat_web.OCR_REPLY_LINES, note="")
    prompt += "\nThis conversation may contain earlier images and answers: ignore them, only the images attached to THIS message count."
    tmp = Path(tempfile.mkdtemp(prefix="qwen_ocr_"))
    try:
        paths = []
        for i, data in enumerate(images, 1):
            if not isinstance(data, (bytes, bytearray)) or not data or len(data) > chat_web.MAX_IMAGE_BYTES:
                raise QwenWebError("Ảnh đính kèm rỗng hoặc quá lớn.")
            duoi = ".png" if bytes(data[:4]) == b"\x89PNG" else ".jpg"
            p = tmp / f"khung-{i:03d}{duoi}"
            p.write_bytes(bytes(data))
            paths.append(str(p).replace("\\", "/"))
        return _chay_hoi(_ocr_trong_trang, paths, prompt, n, kiem_tra_huy)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _ocr_trong_trang(cdp, sid, dung_lai: bool, paths: list, prompt: str, n: int, kiem_tra_huy) -> list:
    ma = _dinh_va_gui(cdp, sid, paths, prompt, kiem_tra_huy, OCR_UPLOAD_TIMEOUT, dung_lai)
    t_send, last, changed = time.time(), "", time.time()
    while time.time() - t_send < OCR_ANSWER_TIMEOUT:
        if kiem_tra_huy:
            kiem_tra_huy()
        time.sleep(1.0)
        cur = grok_web._sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        if cur != last:
            last, changed = cur, time.time()
            continue
        out, done = chat_web.parse_ocr_reply(cur, n)
        if done and time.time() - changed >= 2.0:
            _ket_thuc_lan_hoi(cdp, sid)
            return out
        if time.time() - t_send > 10 and not done and _GIOI_HAN_RE.search(cur):
            raise _het_luot()
        if not done and time.time() - changed >= QUA_TAI_YEN:
            ban = _qua_tai(cur, prompt)                                          # máy chủ Qwen quá tải (lỗi #83): báo ngay thay vì chờ hết OCR_ANSWER_TIMEOUT
            if ban is not None:
                raise ban
        if dung_lai and not done and time.time() - changed >= 5.0 and _CUOC_KHONG_DUNG.search(cur):
            raise QwenCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
    loi = f"{LABEL} không trả lời đúng định dạng sau {OCR_ANSWER_TIMEOUT} giây."
    raise (QwenCuocKhongDung(loi) if dung_lai else QwenWebError(loi))


# ---------------------------------------------------------------- nghe âm thanh (lời gốc + cảm xúc, xem phu_de_qwen)

NGHE_DONE_RE = grok_web.NGHE_DONE_RE
NGHE_DONG_RE = grok_web.NGHE_DONG_RE


@theo_doi("qwen", "nghe âm thanh")
def nghe_am_thanh(path: str, prompt: str, kiem_tra_huy=None, theo_doi=None, do_dai: float | None = None, kiem_tra_cau_dau: float | None = None) -> str:
    """Gửi MỘT file âm thanh và lời nhờ `prompt` cho Qwen, chờ Qwen nghe xong rồi trả toàn bộ chữ sau tin vừa gửi (ít nhất một dòng `giây | cảm xúc | câu`, hoặc dòng `DONE` khi đoạn không có lời).
    Cùng chữ ký với `grok_web.nghe_am_thanh` (`kiem_tra_cau_dau` bị bỏ qua: Qwen chưa có bước nhờ nghe lại câu đầu). Người gọi (`phu_de_grok.parse`) tự đọc các dòng. Lỗi là QwenWebError."""
    if not Path(path).is_file():
        raise QwenWebError("Không thấy file âm thanh để gửi cho Qwen.")
    _kiem_nghi_tai_len()
    han_tai_len = max(NGHE_UPLOAD_TIMEOUT, int(Path(path).stat().st_size / 1_000_000 * NGHE_GIAY_MOI_MB))
    han_tra_loi = max(NGHE_ANSWER_TIMEOUT, int((do_dai or 0) * NGHE_HE_SO_TRA_LOI))
    path = str(path).replace("\\", "/")
    bao = theo_doi or (lambda _t: None)
    return _chay_hoi(_nghe_trong_trang, path, prompt, kiem_tra_huy, bao, han_tai_len, han_tra_loi)


def _nghe_trong_trang(cdp, sid, dung_lai: bool, path: str, prompt: str, kiem_tra_huy, bao, han_tai_len: float, han_tra_loi: float) -> str:
    bao("đang mở qwen...")
    ma = _dinh_va_gui(cdp, sid, [path], prompt, kiem_tra_huy, han_tai_len, dung_lai, bao)
    bao("Qwen đang nghe...")
    t_send, last, changed = time.time(), "", time.time()
    while time.time() - t_send < han_tra_loi:
        if kiem_tra_huy:
            kiem_tra_huy()
        time.sleep(1.0)
        cur = grok_web._sau_ma(chat_web._eval(cdp, sid, "document.body.innerText") or "", ma)
        now = time.time()
        if cur != last:
            last, changed = cur, now
            n = len(NGHE_DONG_RE.findall(cur))
            if n:
                bao(f"Qwen đang trả lời ({n} câu)...")
            continue
        yen = now - changed
        n = len(NGHE_DONG_RE.findall(cur))
        if (NGHE_DONE_RE.search(cur) and yen >= 2.0) or (n and yen >= grok_web.NGHE_YEN_LANG):
            _ket_thuc_lan_hoi(cdp, sid)
            return cur
        if now - t_send > 10 and not n and _GIOI_HAN_RE.search(cur):
            raise _het_luot()
        if not n and yen >= QUA_TAI_YEN:
            ban = _qua_tai(cur, prompt)                                          # máy chủ Qwen quá tải (lỗi #83): báo ngay thay vì chờ NGHE_KHONG_DONG
            if ban is not None:
                raise ban
        if not n and yen >= 5.0 and dung_lai and _CUOC_KHONG_DUNG.search(cur):
            raise QwenCuocKhongDung("trang báo cuộc trò chuyện quá dài hoặc đã đầy")
        if not n and yen >= grok_web.NGHE_KHONG_DONG and now - t_send >= grok_web.NGHE_KHONG_DONG:
            loi = f"{LABEL} trả lời nhưng không có dòng lời nào đúng định dạng (có thể Qwen không nhận hoặc không nghe được file âm thanh). Đoạn cuối trang: \"{cur.strip()[-160:]}\""
            raise (QwenCuocKhongDung(loi) if dung_lai else QwenWebError(loi))
    raise QwenWebError(f"{LABEL} không trả lời xong sau {int(han_tra_loi) // 60} phút.")
