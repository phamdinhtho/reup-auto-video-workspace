"""Đăng nhập một nền tảng bằng một cửa sổ Edge/Chrome RIÊNG của ứng dụng, rồi lấy cookie qua Chrome DevTools.

Vì sao không đọc thẳng cookie từ Edge/Chrome của người dùng: từ Chromium 127 cookie trên Windows mã hoá gắn với ứng
dụng (v20) nên yt-dlp không giải mã được, và file cookie bị khoá khi trình duyệt đang mở. Cửa sổ riêng (hồ sơ
`data/login/<nền tảng>/`, tách khỏi hồ sơ của người dùng) cho phép hỏi cookie đã giải mã qua DevTools ngay khi đăng nhập
xong, rồi ghi bằng đúng đường nhập cookie của ứng dụng (tai_ve/services/cookie_nen_tang.py: cookies/<nền tảng>.txt, quyền 600).

Giá trị cookie không bao giờ ra khỏi server, không vào log hay thông báo; trạng thái chỉ có chữ và số lượng.
Nên dùng TÀI KHOẢN PHỤ (quy ước của dự án). Mỗi lúc chỉ một cửa sổ đăng nhập.

Nền tảng hỗ trợ: Bilibili (đã thử tới bước lấy cookie ẩn danh), Douyin và TikTok (cùng cơ chế, cookie đăng nhập
`sessionid`). YouTube (04/11/2026, người dùng gặp "Sign in to confirm you're not a bot") đi đường HAI GIAI ĐOẠN
(`"thuong": True`) vì Google chặn đăng nhập trên trình duyệt bật cổng gỡ lỗi: (1) cửa sổ THƯỜNG, không có cổng gỡ lỗi, để
người dùng đăng nhập rồi ĐÓNG cửa sổ; (2) mở lại ẩn cùng hồ sơ với cổng gỡ lỗi chỉ để đọc cookie (`_doc_lai`, cùng đường với
`refresh`). Facebook chưa đưa vào (Meta cũng hay chặn).
"""

import os
from pathlib import Path
import subprocess
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.tai_ve.services import cookie_nen_tang as ck

# nền tảng -> (trang đăng nhập, cookie chứng tỏ đã đăng nhập)
LOGINS = {
    "Bilibili": {"url": "https://passport.bilibili.com/login", "cookie": "SESSDATA"},
    "Douyin": {"url": "https://www.douyin.com/", "cookie": "sessionid"},
    "TikTok": {"url": "https://www.tiktok.com/login", "cookie": "sessionid"},
    # `thuong`: Google không cho đăng nhập khi trình duyệt có cổng gỡ lỗi nên đăng nhập ở cửa sổ thường rồi mới đọc cookie
    "YouTube": {"url": "https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F",
                "cookie": "__Secure-3PSID", "thuong": True},
}
LOGIN_ROOT = Path(os.environ.get("PLATFORM_LOGIN_DIR") or THU_MUC_DU_LIEU / "login")
LOGIN_TIMEOUT = 600        # giây chờ người dùng đăng nhập xong
POLL_SECONDS = 2.0
REFRESH_PAGES = {"Bilibili": "https://www.bilibili.com/", "Douyin": "https://www.douyin.com/", "TikTok": "https://www.tiktok.com/",
                 "YouTube": "https://www.youtube.com/"}
REFRESH_SETTLE = 6.0        # giây để trang chạy script và gia hạn cookie trước khi đọc
SETTLE_SECONDS = 10         # giây chờ trang ghi nốt trạng thái đăng nhập (refresh_token) trước khi đóng cửa sổ
TOKEN_KEY = "ac_time_value"  # khoá localStorage chứa refresh_token của Bilibili (cần để Bilibili gia hạn cookie)
AUTO_REFRESH = os.environ.get("LOGIN_AUTO_REFRESH", "1") != "0"
AUTO_INTERVAL = 6 * 3600    # giây giữa hai lần kiểm tra tự làm mới
AUTO_FIRST_DELAY = 120      # giây sau khi khởi động mới kiểm tra lần đầu

_lock = threading.Lock()
_refresh_lock = threading.Lock()   # một lượt làm mới tại một thời điểm (hai trình duyệt cùng hồ sơ sẽ dính vào nhau)
_cancel = threading.Event()
_state = {"platform": None, "state": "idle", "message": "", "count": 0, "started_at": 0.0}


def supported() -> list:
    return list(LOGINS)


def status() -> dict:
    with _lock:
        return dict(_state)


def _set(state: str, message: str = "", count: int = 0) -> None:
    with _lock:
        _state.update(state=state, message=message, count=count)


def to_netscape(cookies: list, platform: str) -> str:
    """Đổi danh sách cookie của DevTools (Storage.getCookies) sang dòng Netscape, chỉ giữ cookie của `platform`."""
    lines = []
    for c in cookies or []:
        try:
            domain = str(c.get("domain") or "")
            host = domain.lstrip(".").lower()
            if ck._nen_tang_cua(host) != platform or not c.get("name"):
                continue
            exp = c.get("expires")
            expiry = int(exp) if isinstance(exp, (int, float)) and exp > 0 else 0   # cookie phiên: 0
            prefix = "#HttpOnly_" if c.get("httpOnly") else ""
            sub = "TRUE" if domain.startswith(".") else "FALSE"
            secure = "TRUE" if c.get("secure") else "FALSE"
            value = str(c.get("value") or "").replace("\t", " ").replace("\n", " ").replace("\r", " ")
            lines.append("\t".join([prefix + domain, sub, str(c.get("path") or "/"), secure, str(expiry), str(c["name"]), value]))
        except (TypeError, ValueError):
            continue
    return "# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n" if lines else ""


def has_login(cookies: list, platform: str) -> bool:
    """Đã đăng nhập khi có cookie đăng nhập của nền tảng (không rỗng)."""
    name = LOGINS[platform]["cookie"]
    return any(c.get("name") == name and c.get("value") and
               ck._nen_tang_cua(str(c.get("domain") or "").lstrip(".").lower()) == platform for c in cookies or [])


def poll_until_logged_in(get_cookies, alive, cancelled, platform: str, timeout: float = LOGIN_TIMEOUT,
                         interval: float = POLL_SECONDS, sleep=time.sleep, clock=time.time) -> list | None:
    """Hỏi cookie định kỳ tới khi đăng nhập xong. Trả danh sách cookie, hoặc None (huỷ / trình duyệt đóng / hết giờ).
    `get_cookies()` trả list; `alive()` cho biết trình duyệt còn mở; `cancelled()` cho biết người dùng huỷ."""
    deadline = clock() + timeout
    while clock() < deadline:
        if cancelled() or not alive():
            return None
        try:
            cookies = get_cookies()
        except Exception:
            cookies = []
        if has_login(cookies, platform):
            return cookies
        sleep(interval)
    return None


def _attach_page(cdp):
    """Gắn vào tab đầu tiên của trình duyệt; trả sessionId hoặc None."""
    try:
        page = next(t for t in cdp.call("Target.getTargets").get("targetInfos") or [] if t.get("type") == "page")
        return cdp.call("Target.attachToTarget", {"targetId": page["targetId"], "flatten": True})["sessionId"]
    except Exception:
        return None


def _has_token(cdp, sid) -> bool:
    """Trang hiện tại có refresh_token của Bilibili trong localStorage không (chỉ trả đúng/sai, không đọc giá trị)."""
    try:
        r = cdp.call("Runtime.evaluate", {"expression": f"!!localStorage.getItem('{TOKEN_KEY}')", "returnByValue": True},
                     session=sid, timeout=10)
        return (r.get("result") or {}).get("value") is True
    except Exception:
        return False


def settle(cdp, platform: str, sleep=time.sleep, seconds: int = SETTLE_SECONDS) -> bool:
    """Sau khi đăng nhập xong: ở lại trang một lúc để trang ghi nốt trạng thái (Bilibili lưu refresh_token vào
    localStorage sau khi báo thành công), rồi về trang chủ nền tảng và chờ tiếp. Trả True nếu thấy refresh_token
    (chỉ có ý nghĩa với Bilibili; nền tảng khác luôn True). Đóng cửa sổ ngay lúc vừa thấy cookie sẽ làm mất bước này."""
    sid = _attach_page(cdp)
    if sid is None:
        return platform != "Bilibili"
    if platform != "Bilibili":
        sleep(3)
        return True
    for _ in range(seconds):
        if _has_token(cdp, sid):
            return True
        sleep(1)
    try:
        cdp.call("Page.navigate", {"url": REFRESH_PAGES[platform]}, session=sid, timeout=30)
    except Exception:
        return False
    for _ in range(seconds):
        sleep(1)
        if _has_token(cdp, sid):
            return True
    return False


def _xoa_phien_cu(cdp, platform: str) -> None:
    """Bấm Đăng nhập nghĩa là muốn đăng nhập MỚI: hồ sơ riêng còn phiên cũ thì `poll_until_logged_in` thấy cookie ngay,
    lưu rồi đóng cửa sổ trong vài giây (người dùng tưởng cửa sổ "mở lên rồi tắt"). Xoá cookie của hồ sơ riêng (chỉ
    chứa các nền tảng đã đăng nhập bằng cửa sổ này) và tải lại trang đăng nhập; file cookies/<nền tảng>.txt cũ giữ
    nguyên tới khi đăng nhập mới thành công."""
    try:
        cdp.call("Storage.clearCookies", timeout=10)
        sid = _attach_page(cdp)
        if sid is not None:
            cdp.call("Page.navigate", {"url": LOGINS[platform]["url"]}, session=sid, timeout=30)
    except Exception:
        pass


def _run(platform: str) -> None:
    exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
    profile = LOGIN_ROOT / platform.lower()
    proc = cdp = None
    try:
        profile.mkdir(parents=True, exist_ok=True)
        try:
            (profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--no-first-run", "--no-default-browser-check", "--lang=vi", "--window-size=520,760",
                 "--remote-debugging-port=0", f"--user-data-dir={profile}", LOGINS[platform]["url"]]
        proc = subprocess.Popen([exe, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, path = dieu_khien_trinh_duyet._doc_cong_dieu_khien(profile, proc)
        cdp = dieu_khien_trinh_duyet._KhachDevTools(f"ws://127.0.0.1:{port}{path}")
        _xoa_phien_cu(cdp, platform)
        _set("waiting", f"Hãy đăng nhập {platform} trong cửa sổ vừa mở (quét mã QR bằng ứng dụng trên điện thoại cũng được).")
        cookies = poll_until_logged_in(
            lambda: cdp.call("Storage.getCookies", timeout=10).get("cookies") or [],
            lambda: proc.poll() is None,
            _cancel.is_set,
            platform,
        )
        if cookies is None:
            _set("failed", "Đã huỷ." if _cancel.is_set() else
                 "Chưa đăng nhập: cửa sổ đã đóng hoặc hết thời gian chờ (10 phút). Bấm nút để thử lại.")
            return
        _set("waiting", "Đã đăng nhập, đang chờ trang ghi nốt phiên (vài giây), xin đừng đóng cửa sổ...")
        has_token = settle(cdp, platform)
        try:
            fresh = cdp.call("Storage.getCookies", timeout=10).get("cookies") or []
            if has_login(fresh, platform):
                cookies = fresh                     # đọc lại sau khi trang ổn định: đủ cookie hơn
        except Exception:
            pass
        result = ck.nhap_cookie(to_netscape(cookies, platform))
        n = (result.get("imported") or {}).get(platform, 0)
        note = "" if has_token else (" Chưa thấy refresh_token nên Bilibili có thể bắt đăng nhập lại sau khoảng 1 ngày."
                                     if platform == "Bilibili" else "")
        _set("done", f"Đã lưu {n} cookie {platform}.{note} Cửa sổ đăng nhập sẽ tự đóng.", n)
    except HTTPException as e:
        _set("failed", str(e.detail))
    except Exception as e:
        # không đưa chi tiết có thể chứa dữ liệu nhạy cảm; chỉ loại lỗi
        _set("failed", f"Không mở được cửa sổ đăng nhập ({type(e).__name__}).")
    finally:
        if cdp:
            try:
                cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
            cdp.close()
        if proc:
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


def _run_thuong(platform: str) -> None:
    """Đăng nhập kiểu thường (YouTube): giai đoạn 1 là cửa sổ KHÔNG có cổng gỡ lỗi để người dùng đăng nhập và đóng lại,
    giai đoạn 2 là `_doc_lai` (trình duyệt ẩn cùng hồ sơ, đọc cookie). Không xoá phiên cũ: hồ sơ đã đăng nhập sẵn thì chỉ cần
    đóng cửa sổ. Giá trị cookie không đi qua đây."""
    exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
    profile = LOGIN_ROOT / platform.lower()
    proc = None
    try:
        profile.mkdir(parents=True, exist_ok=True)
        try:
            (profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--no-first-run", "--no-default-browser-check", "--lang=vi", "--window-size=520,760",
                 "--window-position=60,40", f"--user-data-dir={profile}", LOGINS[platform]["url"]]
        proc = subprocess.Popen([exe, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _set("waiting", f"Hãy đăng nhập {platform} trong cửa sổ vừa mở (chỉ dùng tài khoản phụ). Đăng nhập xong thì ĐÓNG cửa sổ đó "
                        "để AutoReup lưu cookie; nếu đã đăng nhập sẵn thì chỉ cần đóng.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _cancel.is_set():
            time.sleep(POLL_SECONDS)
        if proc.poll() is None:                     # hết giờ hoặc huỷ: đóng giúp
            _set("failed", "Đã huỷ." if _cancel.is_set() else
                 "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        _set("waiting", f"Đang đọc cookie {platform} (vài giây)...")
        kq = _doc_lai(platform, exe, profile)
        if kq.get("refreshed"):
            _set("done", f"Đã lưu {kq.get('count', 0)} cookie {platform}.", int(kq.get("count") or 0))
        else:
            _set("failed", kq.get("message") or f"Chưa thấy phiên đăng nhập {platform}: có thể bạn đóng cửa sổ trước khi đăng nhập xong.")
    except HTTPException as e:
        _set("failed", str(e.detail))
    except Exception as e:
        _set("failed", f"Không mở được cửa sổ đăng nhập ({type(e).__name__}).")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=8)
            except Exception:
                proc.kill()


def _pick(platform: str):
    return next((p for p in LOGINS if p.lower() == (platform or "").lower()), None)


def refresh(platform: str) -> dict:
    """Làm mới êm cookie của một nền tảng đã đăng nhập bằng cửa sổ riêng: mở trình duyệt ẨN với hồ sơ đã đăng nhập,
    truy cập trang chủ để nền tảng gia hạn/đổi cookie, đọc lại và ghi đè cookies/<nền tảng>.txt. Không cần người dùng.
    Trả {"refreshed": bool, "message": str}; hồ sơ hết phiên thì refreshed=False (cần đăng nhập lại)."""
    name = _pick(platform)
    if not name:
        raise HTTPException(404, "Nền tảng này chưa hỗ trợ làm mới tự động.")
    exe = dieu_khien_trinh_duyet.tim_trinh_duyet()
    if not exe:
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy.")
    profile = LOGIN_ROOT / name.lower()
    if not profile.is_dir():
        raise HTTPException(409, f"Chưa đăng nhập {name} bằng cửa sổ riêng nên chưa có gì để làm mới. Hãy bấm Đăng nhập.")
    with _lock:
        if _state["state"] == "waiting":
            raise HTTPException(409, "Đang có một cửa sổ đăng nhập mở, hãy hoàn tất hoặc huỷ trước.")
    return _doc_lai(name, exe, profile)


def _doc_lai(name: str, exe: str, profile: Path) -> dict:
    """Mở trình duyệt ẨN trên hồ sơ đã đăng nhập, vào trang chủ, đọc cookie rồi ghi đè cookies/<nền tảng>.txt.
    Dùng chung cho `refresh` và giai đoạn 2 của đăng nhập kiểu thường (YouTube). Trả thêm `count` = số cookie đã lưu."""
    if not _refresh_lock.acquire(blocking=False):
        return {"refreshed": False, "message": "Đang có một lượt làm mới khác, hãy thử lại sau ít giây."}
    proc = cdp = None
    try:
        try:
            (profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--mute-audio",
                 "--remote-debugging-port=0", f"--user-data-dir={profile}", REFRESH_PAGES[name]]
        proc = subprocess.Popen([exe, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, path = dieu_khien_trinh_duyet._doc_cong_dieu_khien(profile, proc)
        cdp = dieu_khien_trinh_duyet._KhachDevTools(f"ws://127.0.0.1:{port}{path}")
        time.sleep(REFRESH_SETTLE)
        cookies = cdp.call("Storage.getCookies", timeout=10).get("cookies") or []
        sid = _attach_page(cdp)
        missing_token = name == "Bilibili" and sid is not None and not _has_token(cdp, sid)
    except HTTPException:
        raise
    except Exception as e:
        return {"refreshed": False, "message": f"Không làm mới được ({type(e).__name__})."}
    finally:
        if cdp:
            try:
                cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
            cdp.close()
        if proc:
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        _refresh_lock.release()
    if not has_login(cookies, name):
        return {"refreshed": False,
                "message": f"Phiên đăng nhập {name} đã hết hạn. Hãy bấm Đăng nhập lại (nên dùng tài khoản phụ)."}
    result = ck.nhap_cookie(to_netscape(cookies, name))
    n = (result.get("imported") or {}).get(name, 0)
    if missing_token:
        return {"refreshed": True, "count": n, "message": f"Đã đọc lại {n} cookie {name}, nhưng phiên thiếu refresh_token nên "
                                                          "Bilibili không gia hạn được: hãy Đăng nhập lại một lần (đợi tới khi cửa sổ tự đóng)."}
    return {"refreshed": True, "count": n, "message": f"Đã làm mới {n} cookie {name}."}


def needs_refresh(platform: str, now: float | None = None) -> bool:
    """Có file cookie, có hồ sơ đăng nhập riêng, và cookie đăng nhập hết hạn / sắp hết hạn / không ghi hạn."""
    if not (LOGIN_ROOT / platform.lower()).is_dir() or not ck._duong_dan_file(platform).is_file():
        return False
    exp = ck.han_dung_dang_nhap(platform)
    now = time.time() if now is None else now
    return exp is None or exp - now < ck.SO_NGAY_SAP_HET * 86400


def auto_refresh_once() -> dict:
    """Một lượt kiểm tra: làm mới các nền tảng cần làm mới (mỗi nền tảng một trình duyệt ẩn, lần lượt). Trả kết quả."""
    out = {}
    for name in LOGINS:
        if not needs_refresh(name):
            continue
        try:
            out[name] = refresh(name)
        except HTTPException as e:
            out[name] = {"refreshed": False, "message": str(e.detail)}
        except Exception as e:
            out[name] = {"refreshed": False, "message": type(e).__name__}
    return out


def start_auto_refresh() -> None:
    """Luồng nền: sau khi khởi động và mỗi AUTO_INTERVAL giây kiểm tra cookie sắp hết hạn rồi làm mới êm."""
    if not AUTO_REFRESH:
        return

    def loop():
        time.sleep(AUTO_FIRST_DELAY)
        while True:
            try:
                for name, res in auto_refresh_once().items():
                    print(f"Làm mới cookie {name}: {res.get('message')}")
            except Exception:
                pass
            time.sleep(AUTO_INTERVAL)

    threading.Thread(target=loop, daemon=True).start()


def start(platform: str) -> dict:
    """Mở cửa sổ đăng nhập `platform` và theo dõi ở luồng nền. Đang có một cửa sổ chạy thì trả trạng thái hiện có."""
    name = _pick(platform)
    if not name:
        raise HTTPException(404, "Nền tảng này chưa hỗ trợ đăng nhập bằng cửa sổ riêng (hãy nhập file cookies.txt).")
    if not dieu_khien_trinh_duyet.tim_trinh_duyet():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _lock:
        if _state["state"] == "waiting":
            return dict(_state)
        _cancel.clear()
        _state.update(platform=name, state="waiting", message=f"Đang mở cửa sổ đăng nhập {name}...", count=0,
                      started_at=time.time())
    threading.Thread(target=_run_thuong if LOGINS[name].get("thuong") else _run, args=(name,), daemon=True).start()
    return status()


def cancel() -> dict:
    _cancel.set()
    return status()
