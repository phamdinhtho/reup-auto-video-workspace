"""Dịch bằng AI của Annamax (annamax.ai) qua điểm gọi chat mà trang https://annamax.ai/chat.html tự dùng (`POST /v1/chat`).

Khác DeepSeek (`chat_web.py`): KHÔNG cần trình duyệt hay đăng nhập, chỉ là một lời gọi HTTP có thân JSON
`{message, history, email}`; trả `{reply}` hoặc `{error}`. Một lượt hỏi 1 đến 2 giây (đã đo 09/11/2026).

Ràng buộc đã biết (trang giá annamax.ai/pricing.html, 09/11/2026): gói Free chỉ 5 lượt chat mỗi ngày (Individual 40, Pro 150, Business 400)
và "API access" chỉ ghi ở gói Enterprise, tức đây là điểm gọi nội bộ của trang web, không phải API chính thức: có thể đổi hoặc bị chặn
mà không báo trước. **Mỗi tin tối đa 100 từ "theo gói"** (đã đo 09/11/2026 ở chế độ ẩn danh: 101 từ bị 400 "Chat maximum is 100 words per message
for your plan"; từ đếm theo dấu cách nên 300 chữ Hán liền nhau vẫn qua), nên prompt phải gọn và `dich._translate_annamax` chia lô theo số từ
(`max_words()`); mỗi mẩu là MỘT lượt chat nên video dài dễ hết lượt, lô hết lượt thì rơi về Google Translate (có cảnh báo). Server báo giới hạn
nhỏ hơn mức đang dùng thì tự hạ xuống đúng mức đó; gói trả phí có thể nâng bằng `max_words`.

Email là tuỳ chọn: người dùng nhập email tài khoản Annamax của CHÍNH MÌNH để lượt chat tính vào gói của họ; để trống thì gọi ẩn danh
(đã chạy được). Email chỉ gửi tới annamax.ai, nằm trong `data/annamax.json`, không vào log hay thông báo lỗi.
Địa chỉ gọi cố định (`URL`), không nhận địa chỉ từ người dùng (tránh biến server thành proxy mở/SSRF).
"""

import json
import re
import threading
import time
import urllib.error
import urllib.request

from fastapi import HTTPException

from backend.cau_hinh import THU_MUC_DU_LIEU
from backend.services.he_thong.luu_tru import doc_json, ghi_json

LABEL = "Annamax"
URL = "https://annamax.ai/v1/chat"
CONFIG_FILE = THU_MUC_DU_LIEU / "annamax.json"
USER_AGENT = "Mozilla/5.0 (compatible; AutoReup)"
TIMEOUT = 90                 # giây chờ một lượt trả lời
MAX_REPLY_BYTES = 2_000_000  # chặn phản hồi lớn bất thường
ATTEMPTS = 2                 # số lần hỏi một lô khi câu trả lời sai định dạng (mỗi lần tốn một lượt chat của gói)
EMAIL_MAX = 160
DEFAULT_MAX_WORDS = 100      # giới hạn từ mỗi tin của gói Free/ẩn danh (đã đo)
WORDS_MIN, WORDS_MAX = 40, 5000
CONCURRENCY = 2              # tối đa bấy nhiêu lượt cùng lúc tới annamax.ai (các lô/ngôn ngữ lồng tiếng chạy song song)

_slots = threading.BoundedSemaphore(CONCURRENCY)
_last = {"ok": None, "message": "", "at": 0.0}     # kết quả lượt dùng gần nhất, chỉ để giao diện hiển thị
_EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]{1,100}\.[^@\s]{2,20}")
_LIMIT_RE = re.compile(r"maximum is (\d{1,5}) words", re.I)


class AnnamaxError(RuntimeError):
    """Lỗi gọi Annamax; thông báo là tiếng Việt, không chứa email hay nội dung đang dịch."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Annamax")
    except HTTPException:
        return {}                                   # file hỏng thì coi như tắt (không ghi đè)
    return d if isinstance(d, dict) else {}


def enabled() -> bool:
    """Công tắc DỊCH (lời thoại, văn bản): Annamax dịch thay DeepSeek."""
    return _read_config().get("enabled") is True


def meta_enabled() -> bool:
    """Công tắc TÊN VÀ MÔ TẢ video: Annamax viết thay DeepSeek (`dich.compose_meta_annamax`). Độc lập với công tắc dịch."""
    return _read_config().get("meta") is True


def count_words(text: str) -> int:
    """Số từ theo cách server đếm (cắt theo khoảng trắng)."""
    return len(str(text).split())


def max_words() -> int:
    n = _read_config().get("max_words")
    return n if isinstance(n, int) and not isinstance(n, bool) and WORDS_MIN <= n <= WORDS_MAX else DEFAULT_MAX_WORDS


def status() -> dict:
    cfg = _read_config()
    return {
        "label": LABEL,
        "enabled": cfg.get("enabled") is True,
        "meta": cfg.get("meta") is True,
        "email": str(cfg.get("email") or ""),
        "max_words": max_words(),
        "last": dict(_last),
    }


def update(enabled: bool | None = None, email: str | None = None, words: int | None = None, meta: bool | None = None) -> dict:
    """Đổi công tắc dịch, công tắc tên/mô tả, email và/hoặc số từ tối đa mỗi tin (None = giữ nguyên). Email rỗng = gọi ẩn danh."""
    cfg = _read_config()
    if enabled is not None:
        cfg["enabled"] = bool(enabled)
    if meta is not None:
        cfg["meta"] = bool(meta)
    if words is not None:
        if not WORDS_MIN <= words <= WORDS_MAX:
            raise HTTPException(400, f"Số từ tối đa mỗi tin phải từ {WORDS_MIN} đến {WORDS_MAX}.")
        cfg["max_words"] = int(words)
    if email is not None:
        email = email.strip()
        if email and (len(email) > EMAIL_MAX or not _EMAIL_RE.fullmatch(email)):
            raise HTTPException(400, "Email không hợp lệ.")
        cfg["email"] = email
    ghi_json(CONFIG_FILE, cfg, "cấu hình Annamax")
    return status()


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- gọi trang

def _error_text(data) -> str:
    """Chữ lỗi ngắn trong phản hồi `{error: chuỗi | {message}}` (cách trang tự đọc), rỗng nếu không có."""
    e = data.get("error") if isinstance(data, dict) else None
    if isinstance(e, dict):
        e = e.get("message") or e.get("msg")
    return " ".join(str(e).split())[:160].rstrip(" .") if e else ""


def _fail(message: str) -> AnnamaxError:
    _set_last(False, message)
    return AnnamaxError(message)


def ask(prompt: str) -> str:
    """Gửi `prompt` như một tin nhắn MỚI (không kèm lịch sử) và trả chữ của câu trả lời. Lỗi là AnnamaxError."""
    body = json.dumps({"message": prompt, "history": [], "email": _read_config().get("email") or ""}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    status_code, raw = 200, b""
    with _slots:
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read(MAX_REPLY_BYTES)
        except urllib.error.HTTPError as e:         # trang vẫn đọc JSON của phản hồi lỗi: lý do (hết lượt...) nằm ở đó
            status_code = e.code
            try:
                raw = e.read(MAX_REPLY_BYTES)
            except Exception:
                raw = b""
        except Exception:
            raise _fail("Không kết nối được tới Annamax (kiểm tra mạng).") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        data = None
    why = _error_text(data)
    if status_code >= 400 or why:
        m = _LIMIT_RE.search(why)
        if m and int(m.group(1)) < max_words():          # gói thấp hơn mức đang dùng: hạ xuống để lần sau chia lô nhỏ hơn
            try:
                cfg = _read_config()
                cfg["max_words"] = max(WORDS_MIN, int(m.group(1)))
                ghi_json(CONFIG_FILE, cfg, "cấu hình Annamax")
            except Exception:
                pass
        # 402 "Free plan: 5 Annam Chat messages per day. Upgrade for more" (đã gặp 09/11/2026, cả khi gọi ẩn danh) và 429 là hết lượt trong ngày
        if status_code in (402, 429) or re.search(r"per day|upgrade|limit reached|quota|credit|giới hạn|hết lượt|hạn mức", why, re.I):
            raise _fail("Annamax báo hết lượt chat trong ngày" + (f" ({why})" if why else "")
                        + ": gói Free chỉ có 5 lượt mỗi ngày, hãy đợi sang ngày mới hoặc nâng gói.")
        raise _fail(f"Annamax trả lỗi {status_code}" + (f": {why}" if why else "") + ".")
    reply = data.get("reply") if isinstance(data, dict) else None
    if not isinstance(reply, str) or not reply.strip():
        raise _fail("Annamax không trả lời (hoặc trả sai định dạng).")
    _set_last(True)
    return reply
