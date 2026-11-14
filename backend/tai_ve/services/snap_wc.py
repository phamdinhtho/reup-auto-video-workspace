"""Tải video Bilibili qua dịch vụ ngoài snapwc.com bằng một trình duyệt thật (Edge/Chrome) điều khiển qua DevTools.

Vì sao: CDN của Bilibili ghìm/cắt các luồng tải ẩn danh từ máy chủ (đã đo 14/10/2026: luồng 852p H.264 bị cắt ở 208 KiB mọi
lần, cả video 8 phút kẹt hơn 4 phút), trong khi snapwc.com trả MỘT file mp4 H.264 + AAC đủ độ dài, 720p, ~1,4 MB/s
(64 MB trong ~60 giây). Người dùng chấp nhận phụ thuộc dịch vụ này và muốn nó được ƯU TIÊN cho Bilibili.

Cách làm: API của dịch vụ mã hoá yêu cầu và phản hồi ngay trong JS của trang, và máy chủ không kết nối thẳng được
(TLS bị reset) nên không gọi HTTP được; ta mở một trình duyệt thật với hồ sơ riêng (`data/snapwc-browser/`), dán link, bấm
lấy liên kết, bấm "Tải xuống" và nhận file ở thư mục tạm (`data/snapwc-dl/`). Mọi thứ về mã hoá do trang tự lo.

Giới hạn đã biết: trang có thể bật captcha hoặc đổi giao diện bất cứ lúc nào; khi đó `fetch` ném `SnapError` và người gọi
(Kho) quay về tải trực tiếp. Sau vài lần hỏng liền nhau thì nghỉ `COOLDOWN` giây để không tốn thời gian chờ mỗi video.
Link gửi cho dịch vụ luôn là dạng chuẩn https://www.bilibili.com/video/<BV|av>... (bỏ tham số theo dõi như vd_source).
Tắt bằng SNAPWC=0 hoặc công tắc ở Cài đặt; chọn trình duyệt bằng CHROME_PATH; hiện cửa sổ để gỡ lỗi bằng SNAPWC_SHOW=1.
"""

import atexit
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from urllib.parse import parse_qs, urlparse

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi

PAGE_URL = "https://snapwc.com/vi/bilibili"
ENV_ENABLED = os.environ.get("SNAPWC", "1") != "0"
SHOW = os.environ.get("SNAPWC_SHOW", "0") == "1"
PROFILE_DIR = Path(os.environ.get("SNAPWC_DIR") or THU_MUC_DU_LIEU / "snapwc-browser")
DL_ROOT = Path(os.environ.get("SNAPWC_DL_DIR") or THU_MUC_DU_LIEU / "snapwc-dl")
CONFIG_FILE = THU_MUC_DU_LIEU / "snapwc.json"

PAGE_TIMEOUT = 45        # giây chờ trang dựng xong ô nhập
RESULT_TIMEOUT = 90      # giây chờ dịch vụ trả nút "Tải xuống" sau khi gửi link
DL_STALL = 120           # giây đang tải mà số byte không tăng thì bỏ cuộc
DL_MAX = 1800            # giây tối đa cho một video
FILE_WAIT = 60           # giây chờ file xuất hiện ở thư mục tải sau khi trang báo xong
POLL = 1.0
IDLE_CLOSE = 180         # giây không dùng thì đóng trình duyệt
COOLDOWN = 600           # giây nghỉ sau FAIL_LIMIT lần hỏng liền nhau (captcha, bị chặn, đổi giao diện)
FAIL_LIMIT = 2
ROW_GRACE = 12           # giây chờ dòng định dạng video hiện sau khi đã thấy nút đầu tiên; quá thì lấy nút đầu
TARGET_HEIGHT = 1080       # ưu tiên bản có cạnh ngắn 1080 (1080×1920 dọc, 1920×1080 ngang) nếu dịch vụ cho nhiều lựa chọn
MIN_DURATION_RATIO = 0.9  # file nhận về phải dài ít nhất từng này so với thời lượng video (bắt file cụt)

_lock = threading.Lock()
_session = None
_reaper_started = False
_state = {"fails": 0, "cooldown_until": 0.0, "last_error": "", "last_ok_at": 0.0}


class SnapError(RuntimeError):
    """Lỗi khi tải qua snapwc. `kind`: invalid | browser | captcha | blocked | timeout | stalled | cancelled | bad_file."""

    def __init__(self, message: str, kind: str = "blocked"):
        super().__init__(message)
        self.kind = kind


# ---------------------------------------------------------------- cấu hình
def _config() -> dict:
    try:
        data = doc_json(CONFIG_FILE, "cấu hình snapwc")
    except Exception:
        data = None
    return data if isinstance(data, dict) else {}


def enabled() -> bool:
    return ENV_ENABLED and bool(_config().get("enabled", True))


def available() -> bool:
    """Bật, có trình duyệt, và không đang nghỉ vì hỏng liên tiếp."""
    return enabled() and dieu_khien_trinh_duyet.tim_trinh_duyet() is not None and time.time() >= _state["cooldown_until"]


def set_enabled(on: bool) -> dict:
    cfg = _config()
    cfg["enabled"] = bool(on)
    ghi_json(CONFIG_FILE, cfg, "cấu hình snapwc", "thư mục dữ liệu")
    if not on:
        _state["fails"], _state["cooldown_until"] = 0, 0.0
    return status()


def status() -> dict:
    left = max(0, int(_state["cooldown_until"] - time.time()))
    return {
        "enabled": enabled(), "env_enabled": ENV_ENABLED, "browser": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None,
        "cooldown_seconds": left, "last_error": _state["last_error"] or None,
        "last_ok_at": _state["last_ok_at"] or None,
    }


def _record(ok: bool, message: str = "", kind: str = "") -> None:
    if ok:
        _state.update(fails=0, last_error="", last_ok_at=time.time())
        return
    _state["last_error"] = message[:300]
    if kind in ("captcha", "blocked", "timeout"):
        _state["fails"] += 1
        if _state["fails"] >= FAIL_LIMIT:
            _state["cooldown_until"] = time.time() + COOLDOWN
            _state["fails"] = 0


# ---------------------------------------------------------------- link
_ID = re.compile(r"/video/(BV[0-9A-Za-z]{10}|av\d+)", re.I)


def canonical_url(url: str) -> str:
    """Link chuẩn của một video Bilibili để gửi cho dịch vụ (bỏ tham số theo dõi). SnapError(invalid) nếu không phải
    link video thường (b23.tv rút gọn, trang kênh...) hoặc là phần p>1 của video nhiều phần."""
    u = urlparse((url or "").strip())
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or not (host == "bilibili.com" or host.endswith(".bilibili.com")):
        raise SnapError("Không phải link video bilibili.com", "invalid")
    m = _ID.search(u.path)
    if not m:
        raise SnapError("Link không có mã video (BV/av)", "invalid")
    part = (parse_qs(u.query).get("p") or ["1"])[0]
    if part.isdigit() and int(part) > 1:
        raise SnapError("Video nhiều phần: chỉ tải trực tiếp được phần được chọn", "invalid")
    vid = m.group(1)
    return f"https://www.bilibili.com/video/{vid[:2].upper() + vid[2:] if vid[:2].lower() == 'bv' else vid.lower()}"


# ---------------------------------------------------------------- script chạy trong trang
# Mỗi script mở đầu bằng một chú thích /*tên*/ để bản thử (CDP giả) nhận ra nó.
_STATE_SCRIPT = r"""/*state*/(() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const input = document.querySelector('form input[type="text"], form input:not([type])');
  const title = document.title || '';
  const challenge = /just a moment|attention required|verify you are human|xác minh/i.test(title);
  const captcha = !!document.querySelector('iframe[src*="captcha" i], iframe[src*="turnstile" i], iframe[src*="recaptcha" i], .cf-turnstile, [class*="captcha" i]');
  const FMT = /mp4|webm|mkv|mov|mp3|m4a|\b\d{3,4}\s*p\b|\d{3,4}\s*[x×]\s*\d{3,4}|ảnh bìa|cover|original/i;
  const buttons = [...document.querySelectorAll('button, a[role="button"]')].filter(vis).map((b) => {
    const t = (b.innerText || '').replace(/\s+/g, ' ').trim();
    // dòng định dạng của nút: tổ tiên GẦN NHẤT có chữ định dạng/độ phân giải mà vẫn là một dòng nhỏ (không phải cả trang)
    let row = '', el = b.parentElement;
    for (let i = 0; i < 6 && el; i++, el = el.parentElement) {
      const txt = (el.innerText || '').replace(/\s+/g, ' ').trim();
      if (txt.length > 240) break;
      if (FMT.test(txt)) { row = txt; break; }
    }
    const r = b.getBoundingClientRect();
    return {t: t.slice(0, 60), ctx: row.slice(0, 200), x: r.x + r.width / 2, y: r.y + r.height / 2,
            inForm: !!b.closest('form')};
  // Nút gửi "Lấy liên kết tải xuống" nằm trong form và cũng chứa chữ "tải xuống": loại ra, chỉ lấy nút ở khu kết quả
  }).filter((b) => !b.inForm && /tải xuống|download/i.test(b.t) && !/lấy liên kết|get (download )?link/i.test(b.t) && b.t.length < 40);
  return JSON.stringify({ready: document.readyState, hasInput: !!input, title: title.slice(0, 80), challenge, captcha, buttons,
    text: (document.body.innerText || '').replace(/\s+/g, ' ').slice(0, 220)});
})()"""

# Điền link vào ô, trả toạ độ nút gửi để bấm bằng chuột thật (isTrusted)
_FILL_SCRIPT = r"""/*fill*/(() => {
  const input = document.querySelector('form input[type="text"], form input:not([type])');
  if (!input) return JSON.stringify({ok: false, why: 'no-input'});
  input.focus();
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  setter.call(input, __URL__);
  input.dispatchEvent(new Event('input', {bubbles: true}));
  input.dispatchEvent(new Event('change', {bubbles: true}));
  const btn = input.form && input.form.querySelector('button[type="submit"]');
  if (!btn) return JSON.stringify({ok: false, why: 'no-submit'});
  btn.scrollIntoView({block: 'center'});
  const r = btn.getBoundingClientRect();
  return JSON.stringify({ok: true, x: r.x + r.width / 2, y: r.y + r.height / 2});
})()"""

# Tiến độ nằm trong iframe cùng gốc (snapwc.com/vi/iframe-download): "Đã tải 37.5 MB / 64.0 MB", "Tải xuống hoàn tất"
_PROGRESS_SCRIPT = r"""/*progress*/(() => {
  const texts = [];
  for (const f of document.querySelectorAll('iframe')) {
    try { texts.push((f.contentDocument && f.contentDocument.body.innerText) || ''); } catch (e) {}
  }
  texts.push(document.body.innerText || '');
  const all = texts.join(' ').replace(/\s+/g, ' ');
  const m = all.match(/([\d.,]+)\s*(KB|MB|GB)\s*\/\s*([\d.,]+)\s*(KB|MB|GB)/i);
  const unit = {kb: 1024, mb: 1048576, gb: 1073741824};
  const num = (s) => parseFloat(s.replace(',', '.'));
  return JSON.stringify({
    done: /hoàn tất|download complete|completed/i.test(all),
    got: m ? num(m[1]) * unit[m[2].toLowerCase()] : null,
    total: m ? num(m[3]) * unit[m[4].toLowerCase()] : null,
    text: all.slice(0, 160)
  });
})()"""


# ---------------------------------------------------------------- trình duyệt
def _close_session() -> None:
    global _session
    s, _session = _session, None
    if not s:
        return
    try:
        s["cdp"].call("Browser.close", timeout=3)
    except Exception:
        pass
    s["cdp"].close()
    try:
        s["proc"].wait(timeout=8)
    except Exception:
        s["proc"].kill()


def _reap_idle() -> None:
    while True:
        time.sleep(15)
        s = _session
        if s is not None and time.time() - s["used"] > IDLE_CLOSE and _lock.acquire(blocking=False):
            try:
                _close_session()
            finally:
                _lock.release()


def _launch():
    exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
    if not exe:
        raise SnapError("Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH).", "browser")
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        (PROFILE_DIR / "DevToolsActivePort").unlink()
    except OSError:
        pass
    flags = ["--no-first-run", "--no-default-browser-check", "--lang=vi", "--window-size=1100,800",
             "--remote-debugging-port=0", f"--user-data-dir={PROFILE_DIR}", "--mute-audio"]
    if not SHOW:
        # Cửa sổ thường (headless dễ bị Cloudflare chặn), đặt ngoài màn hình; tắt các cơ chế giảm tốc cho tab bị che
        flags += ["--window-position=-32000,-32000", "--disable-features=CalculateNativeWinOcclusion",
                  "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                  "--disable-background-timer-throttling"]
    proc = subprocess.Popen([exe, *flags, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port, path = dieu_khien_trinh_duyet._doc_cong_dieu_khien(PROFILE_DIR, proc)
        return proc, dieu_khien_trinh_duyet._KhachDevTools(f"ws://127.0.0.1:{port}{path}")
    except Exception as e:
        try:
            proc.kill()
        except Exception:
            pass
        raise SnapError(f"Không mở được trình duyệt: {e}", "browser") from e


def _page():
    """(DevTools, sessionId) của tab làm việc; mở trình duyệt nếu chưa có. Gọi khi đang giữ _lock."""
    global _session, _reaper_started
    if _session is not None and _session["proc"].poll() is not None:
        _close_session()
    if _session is None:
        proc, cdp = _launch()
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
            _session = {"proc": proc, "cdp": cdp, "sid": sid, "target": target, "used": time.time()}
        except Exception as e:
            try:
                cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
            cdp.close()
            proc.kill()
            raise SnapError(f"Trình duyệt không sẵn sàng: {e}", "browser") from e
        if not _reaper_started:
            _reaper_started = True
            atexit.register(_close_session)
            threading.Thread(target=_reap_idle, daemon=True).start()
    _session["used"] = time.time()
    return _session["cdp"], _session["sid"]


def _eval(cdp, sid, expression: str, timeout: float = 20):
    r = cdp.call("Runtime.evaluate", {"expression": expression, "returnByValue": True}, session=sid, timeout=timeout)
    return (r.get("result") or {}).get("value")


def _json(cdp, sid, expression: str) -> dict:
    try:
        d = json.loads(_eval(cdp, sid, expression))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _click(cdp, sid, x: float, y: float) -> None:
    """Bấm chuột thật (isTrusted) tại (x, y) của khung nhìn."""
    for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
        cdp.call("Input.dispatchMouseEvent",
                 {"type": typ, "x": x, "y": y, "button": "left", "buttons": 1 if typ == "mousePressed" else 0, "clickCount": 1},
                 session=sid)


def _cancelled(job: dict | None) -> bool:
    return bool(job and job.get("cancel"))


def _wait(cond, timeout: float, job: dict | None, step: float = POLL):
    """Gọi cond() tới khi trả giá trị thật hoặc hết `timeout` giây; kiểm tra huỷ giữa các lần."""
    end = time.time() + timeout
    while True:
        if _cancelled(job):
            raise SnapError("Đã huỷ", "cancelled")
        v = cond()
        if v:
            return v
        if time.time() >= end:
            return None
        time.sleep(step)


_NOT_VIDEO = re.compile(r"ảnh bìa|cover|thumbnail|mp3|m4a|âm thanh|audio", re.I)


def resolution_of(text: str) -> int | None:
    """Cạnh NGẮN của độ phân giải ghi trong dòng định dạng ("1080 x 1920", "1920x1080", "720p", "Full HD", "4K"); None nếu không có.
    Cạnh ngắn để video dọc 1080×1920 và video ngang 1920×1080 đều là "1080"."""
    t = (text or "").lower()
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", t)
    if m:
        return min(int(m.group(1)), int(m.group(2)))
    m = re.search(r"\b(\d{3,4})\s*p\b", t)
    if m:
        return int(m.group(1))
    for pat, val in ((r"full\s*hd|\bfhd\b", 1080), (r"\b4k\b|\buhd\b", 2160), (r"\b2k\b|\bqhd\b", 1440)):
        if re.search(pat, t):
            return val
    return None


def quality_rank(text: str, target: int = 1080) -> tuple:
    """Thứ hạng của một dòng định dạng (nhỏ hơn là tốt hơn): đúng `target` (1080×1920) → không ghi độ phân giải (Original,
    thường là bản gốc cao nhất) → thấp hơn target (cao nhất trước) → cao hơn target (thấp nhất trước)."""
    h = resolution_of(text)
    if h is None:
        return (1, 0)
    if h == target:
        return (0, 0)
    return (2, -h) if h < target else (3, h)


def _pick_button(buttons: list, target: int = 1080) -> dict | None:
    """Nút tải của video ưu tiên độ phân giải `target` (1080×1920); bỏ ảnh bìa/âm thanh. Không nhận ra dòng nào thì lấy nút đầu."""
    video = [b for b in buttons if (b.get("ctx") or "") and not _NOT_VIDEO.search(b["ctx"])]
    if video:
        return min(video, key=lambda b: quality_rank(b["ctx"], target))
    return buttons[0] if buttons else None


# ---------------------------------------------------------------- kiểm tra file
def probe(path: Path) -> dict:
    """{duration, has_video, has_audio, width, height} bằng ffprobe; ném SnapError(bad_file) nếu không đọc được."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True)
        info = json.loads(out.stdout)
    except Exception as e:
        raise SnapError(f"File nhận về không đọc được bằng ffprobe: {e}", "bad_file") from e
    streams = info.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    try:
        duration = float((info.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {"duration": duration, "has_video": bool(v), "has_audio": bool(a),
            "width": v and v.get("width"), "height": v and v.get("height")}


def validate(path: Path, expected_duration: float | None) -> dict:
    info = probe(path)
    if not info:
        return info                                   # không có ffprobe: không kiểm tra được
    if not info["has_video"]:
        raise SnapError("File nhận về không có hình", "bad_file")
    dur = info.get("duration") or 0
    if expected_duration and dur < expected_duration * MIN_DURATION_RATIO:
        raise SnapError(f"File nhận về ngắn bất thường ({dur:.0f}s so với {expected_duration:.0f}s)", "bad_file")
    return info


# ---------------------------------------------------------------- tải
def _find_file(out_dir: Path) -> Path | None:
    done = [p for p in out_dir.glob("*") if p.is_file() and p.suffix.lower() in (".mp4", ".m4v", ".mov") and p.stat().st_size > 0]
    busy = [p for p in out_dir.glob("*") if p.suffix.lower() in (".crdownload", ".tmp")]
    if busy or not done:
        return None
    return max(done, key=lambda p: p.stat().st_size)


def fetch(url: str, job: dict | None = None, expected_duration: float | None = None, on_progress=None) -> Path:
    """Tải video Bilibili `url` qua snapwc.com vào thư mục tạm riêng và trả đường dẫn file mp4 đã kiểm tra.
    `job` (dict có "cancel") để huỷ; `on_progress(phần_trăm)` được gọi khi biết tiến độ. Lỗi: SnapError."""
    link = canonical_url(url)
    if not enabled():
        raise SnapError("snapwc đang tắt", "invalid")
    out_dir = DL_ROOT / tao_ma_moi()
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        with _lock:
            path = _fetch_locked(link, out_dir, job, expected_duration, on_progress)
        _record(True)
        return path
    except SnapError as e:
        shutil.rmtree(out_dir, ignore_errors=True)
        _record(False, str(e), e.kind)
        raise
    except Exception as e:
        shutil.rmtree(out_dir, ignore_errors=True)
        _record(False, str(e), "blocked")
        raise SnapError(f"Lỗi khi tải qua snapwc: {str(e)[:200]}", "blocked") from e


def _fetch_locked(link: str, out_dir: Path, job: dict | None, expected_duration: float | None, on_progress) -> Path:
    cdp, sid = _page()
    started = time.time()
    # Dọn các tab quảng cáo còn sót lại từ lần trước, chỉ giữ tab làm việc
    try:
        for t in cdp.call("Target.getTargets").get("targetInfos") or []:
            if t.get("type") == "page" and t.get("targetId") != _session["target"]:
                cdp.call("Target.closeTarget", {"targetId": t["targetId"]})
    except Exception:
        pass
    cdp.call("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(out_dir.resolve())})
    cdp.call("Page.navigate", {"url": PAGE_URL}, session=sid, timeout=PAGE_TIMEOUT)

    def page_ready():
        st = _json(cdp, sid, _STATE_SCRIPT)
        if st.get("challenge") or st.get("captcha"):
            return {"blocked": True, **st}
        return st if st.get("ready") == "complete" and st.get("hasInput") else None

    st = _wait(page_ready, PAGE_TIMEOUT, job)
    if not st:
        raise SnapError("Trang snapwc không dựng xong ô nhập (đổi giao diện hoặc bị chặn)", "timeout")
    if st.get("blocked"):
        raise SnapError("snapwc yêu cầu xác minh (captcha/Cloudflare)", "captcha")

    fill = _json(cdp, sid, _FILL_SCRIPT.replace("__URL__", json.dumps(link)))
    if not fill.get("ok"):
        raise SnapError(f"Không điền được link vào trang snapwc ({fill.get('why')})", "timeout")
    time.sleep(0.4)
    _click(cdp, sid, fill["x"], fill["y"])

    first_seen = []

    def result():
        s = _json(cdp, sid, _STATE_SCRIPT)
        if s.get("challenge") or s.get("captcha"):
            return {"blocked": True, **s}
        buttons = s.get("buttons") or []
        if not buttons:
            return None
        first_seen.append(time.time())
        # Danh sách định dạng hiện dần: đợi tới khi có nút kèm dòng định dạng video (tránh bấm nhầm nút khác ở nhịp đầu)
        has_video_row = any((b.get("ctx") or "") and not _NOT_VIDEO.search(b["ctx"]) for b in buttons)
        return s if has_video_row or time.time() - first_seen[0] > ROW_GRACE else None

    res = _wait(result, RESULT_TIMEOUT, job)
    if not res:
        last = _json(cdp, sid, _STATE_SCRIPT).get("text") or ""
        raise SnapError(f"snapwc không trả liên kết tải sau {RESULT_TIMEOUT}s: {last[:120]!r}", "timeout")
    if res.get("blocked"):
        raise SnapError("snapwc yêu cầu xác minh (captcha)", "captcha")
    btn = _pick_button(res["buttons"], TARGET_HEIGHT)
    _click(cdp, sid, btn["x"], btn["y"])

    # Trang tự tải file trong iframe rồi mới đưa cho trình duyệt lưu: theo dõi số byte đã tải trong iframe
    last_got, last_change = -1.0, time.time()
    deadline = started + DL_MAX
    finished = False
    while time.time() < deadline:
        if _cancelled(job):
            raise SnapError("Đã huỷ", "cancelled")
        p = _json(cdp, sid, _PROGRESS_SCRIPT)
        got, total = p.get("got"), p.get("total")
        if got is not None and got != last_got:
            last_got, last_change = got, time.time()
            if total and on_progress:
                on_progress(min(99.0, got * 100.0 / total))
        if p.get("done") or _find_file(out_dir):
            finished = True
            break
        if time.time() - last_change > DL_STALL:
            shown = (p.get("text") or "")[:90]
            raise SnapError(f"snapwc không tải thêm được byte nào trong {DL_STALL}s (trang ghi: {shown!r})", "stalled")
        time.sleep(POLL)
    if not finished:
        raise SnapError("Quá thời gian tải qua snapwc", "timeout")

    f = _wait(lambda: _find_file(out_dir), FILE_WAIT, job)
    if not f:
        raise SnapError("Trang báo xong nhưng trình duyệt không lưu file (có thể bị chặn tải nhiều file)", "blocked")
    time.sleep(0.5)
    validate(f, expected_duration)
    return f
